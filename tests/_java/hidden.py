# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Lists every class, method and field that a dex refers to and that Google's android.jar does not have.

Usage: python3 -I hidden.py --jar android.jar --dex FILE [--dex FILE ...] --src SRC_ROOT [--ref-dex REF.dex]

--dex      a classes.dex, or an APK (its classes.dex is read). Only the dex tables are read (type_ids, method_ids,
           field_ids, class_defs and class_data), never the bytecode.
--src      the sources as built (bridge/ and app/). Reflection names are read from them: Class.forName, getMethod,
           getDeclaredMethod, getField, getDeclaredField, getDeclaredConstructor, and Hidden.call / Hidden.field.
--ref-dex  optional: a dex of a reference build. It gives the descriptor of a member that the new sources reach
           by name only (reflection). Without it such a member is listed with its parameter types only.

A member is found when it is declared in its class, or in a superclass or interface that is in the jar or in the dex.
A class that is in neither is hidden. A member not found in a hierarchy that is fully known is missing.
"""
import argparse
import os
import re
import struct
import sys
import zipfile

NO_INDEX = 0xFFFFFFFF
PRIMITIVES = {'int': 'I', 'long': 'J', 'boolean': 'Z', 'byte': 'B', 'short': 'S', 'char': 'C',
              'float': 'F', 'double': 'D', 'void': 'V'}


class JarClasses:
    """Declared members of the classes in a jar, read from the class files when first needed."""

    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)
        self.names = {n[:-len('.class')] for n in self.zip.namelist() if n.endswith('.class')}
        self.cache = {}

    def has(self, cls):
        return cls in self.names

    def info(self, cls):
        if cls not in self.names:
            return None
        if cls not in self.cache:
            self.cache[cls] = parse_class_file(self.zip.read(cls + '.class'))
        return self.cache[cls]


def parse_class_file(data):
    """Name, supertypes, and the declared fields and methods (name, descriptor) of one class file."""
    count = struct.unpack_from('>H', data, 8)[0]
    pos = 10
    utf, classes = {}, {}
    i = 1
    while i < count:
        tag = data[pos]
        if tag == 1:
            n = struct.unpack_from('>H', data, pos + 1)[0]
            utf[i] = data[pos + 3:pos + 3 + n].decode('utf-8', 'replace')
            pos += 3 + n
        elif tag == 7:
            classes[i] = struct.unpack_from('>H', data, pos + 1)[0]
            pos += 3
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            pos += 5
        elif tag in (5, 6):
            pos += 9
            i += 1
        elif tag in (8, 16, 19, 20):
            pos += 3
        elif tag == 15:
            pos += 4
        else:
            raise ValueError('constant pool tag %d' % tag)
        i += 1
    _access, this_idx, super_idx, n_if = struct.unpack_from('>HHHH', data, pos)
    pos += 8
    interfaces = []
    for _ in range(n_if):
        interfaces.append(utf[classes[struct.unpack_from('>H', data, pos)[0]]])
        pos += 2
    supers = ([] if super_idx == 0 else [utf[classes[super_idx]]]) + interfaces
    sets = {}
    for kind in ('fields', 'methods'):
        n = struct.unpack_from('>H', data, pos)[0]
        pos += 2
        found = set()
        for _ in range(n):
            _acc, name_idx, desc_idx, n_attr = struct.unpack_from('>HHHH', data, pos)
            pos += 8
            found.add((utf[name_idx], utf[desc_idx]))
            for _ in range(n_attr):
                pos += 6 + struct.unpack_from('>I', data, pos + 2)[0]
        sets[kind] = found
    return {'name': utf[classes[this_idx]], 'supers': supers, 'fields': sets['fields'], 'methods': sets['methods']}


def uleb(data, pos):
    result = shift = 0
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if b < 0x80:
            return result, pos
        shift += 7


def mutf8(raw):
    return raw.replace(b'\xc0\x80', b'\x00').decode('utf-8', 'replace')


def binary(desc):
    """'Lx/y/Z;' -> 'x/y/Z'; anything else (primitive, array) -> None."""
    return desc[1:-1] if desc.startswith('L') and desc.endswith(';') else None


class Dex:
    """The tables of one dex file, and for each class defined in it: supertypes, fields and methods."""

    def __init__(self, data, origin):
        self.origin = origin
        h = struct.unpack_from('<26I', data, 0)
        string_n, string_off, type_n, type_off, proto_n, proto_off = h[14], h[15], h[16], h[17], h[18], h[19]
        field_n, field_off, method_n, method_off, class_n, class_off = h[20], h[21], h[22], h[23], h[24], h[25]
        self.strings = []
        for i in range(string_n):
            pos = struct.unpack_from('<I', data, string_off + 4 * i)[0]
            _size, pos = uleb(data, pos)
            self.strings.append(mutf8(data[pos:data.index(b'\x00', pos)]))
        self.types = [self.strings[struct.unpack_from('<I', data, type_off + 4 * i)[0]] for i in range(type_n)]
        self.protos = []
        for i in range(proto_n):
            _shorty, ret, params = struct.unpack_from('<III', data, proto_off + 12 * i)
            plist = []
            if params:
                n = struct.unpack_from('<I', data, params)[0]
                plist = [self.types[struct.unpack_from('<H', data, params + 4 + 2 * j)[0]] for j in range(n)]
            self.protos.append((self.types[ret], plist))
        # (class binary name, member name, field type) and (class binary name, member name, method descriptor)
        self.field_refs = []
        for i in range(field_n):
            cls, typ, name = struct.unpack_from('<HHI', data, field_off + 8 * i)
            self.field_refs.append((self.types[cls], self.strings[name], self.types[typ]))
        self.method_refs = []
        for i in range(method_n):
            cls, proto, name = struct.unpack_from('<HHI', data, method_off + 8 * i)
            ret, plist = self.protos[proto]
            self.method_refs.append((self.types[cls], self.strings[name], '(' + ''.join(plist) + ')' + ret))
        self.classes = {}
        for i in range(class_n):
            cls, _acc, sup, ifoff, _src, _ann, data_off, _static = struct.unpack_from('<8I', data, class_off + 32 * i)
            ifaces = []
            if ifoff:
                n = struct.unpack_from('<I', data, ifoff)[0]
                ifaces = [self.types[struct.unpack_from('<H', data, ifoff + 4 + 2 * j)[0]] for j in range(n)]
            fields, methods = set(), set()
            if data_off:
                pos = data_off
                counts = []
                for _ in range(4):
                    v, pos = uleb(data, pos)
                    counts.append(v)
                sf, inf, dm, vm = counts
                # each of the four lists restarts its index deltas at zero (DEX spec, class_data_item)
                for size, is_field in ((sf, True), (inf, True), (dm, False), (vm, False)):
                    idx = 0
                    for _ in range(size):
                        d, pos = uleb(data, pos)
                        idx += d
                        _acc, pos = uleb(data, pos)
                        if not is_field:
                            _code, pos = uleb(data, pos)
                            methods.add((self.method_refs[idx][1], self.method_refs[idx][2]))
                        else:
                            fields.add((self.field_refs[idx][1], self.field_refs[idx][2]))
            supers = ([] if sup == NO_INDEX else [binary(self.types[sup]) or self.types[sup]]) + \
                     [binary(t) for t in ifaces]
            self.classes[binary(self.types[cls])] = {'supers': supers, 'fields': fields, 'methods': methods}


def load_dex(path):
    """A dex, or the classes.dex inside an APK."""
    if path.endswith('.apk'):
        with zipfile.ZipFile(path) as z:
            return Dex(z.read('classes.dex'), path)
    with open(path, 'rb') as f:
        return Dex(f.read(), path)


class Resolver:
    def __init__(self, jar, dexes):
        self.jar = jar
        self.dex_classes = {}
        self.dex_names = set()
        for dex in dexes:
            self.dex_classes.update(dex.classes)
            for t in dex.types:
                if binary(t):
                    self.dex_names.add(binary(t))

    def known(self, cls):
        return cls in self.dex_classes or self.jar.has(cls)

    def info(self, cls):
        """Declared members and supertypes, from the dex first, then the jar. None when the class is hidden."""
        if cls in self.dex_classes:
            return self.dex_classes[cls]
        return self.jar.info(cls)

    def lookup(self, cls, name, desc, kind):
        """('found', None), ('hidden', the hidden class met) or ('missing', None)."""
        key = 'methods' if kind == 'method' else 'fields'
        queue, seen, hidden, object_added = [cls], set(), None, False
        while queue:
            c = queue.pop(0)
            if c in seen:
                continue
            seen.add(c)
            info = self.info(c)
            if info is None:
                hidden = hidden or c
                continue
            if (name, desc) in info[key]:
                return 'found', None
            queue.extend(info['supers'])
            if kind == 'method' and not object_added:       # an interface also has the methods of Object
                queue.append('java/lang/Object')
                object_added = True
        return ('hidden', hidden) if hidden else ('missing', None)

    def hidden_supertype(self, cls):
        """The first class in the supertype chain of a dex class that is hidden, or None."""
        queue, seen = list(self.info(cls)['supers']), set()
        while queue:
            c = queue.pop(0)
            if c in seen:
                continue
            seen.add(c)
            info = self.info(c)
            if info is None:
                return c
            queue.extend(info['supers'])
        return None


RE_IMPORT = re.compile(r'import (static )?([\w.]+)(\.\*)?;')
RE_FORNAME = re.compile(r'Class\.forName\(\s*"([^"]+)"\s*\)')
RE_CLASS_CALL = re.compile(r'\b([A-Za-z_][\w.]*)\s*\.\s*class\s*\.\s*(getMethod|getDeclaredMethod|getField|'
                           r'getDeclaredField|getDeclaredConstructor)\s*\(([^)]*)\)')
RE_FORNAME_CALL = re.compile(r'Class\.forName\(\s*"([^"]+)"\s*\)\s*\.\s*(getMethod|getDeclaredMethod|getField|'
                             r'getDeclaredField|getDeclaredConstructor)\s*\(([^)]*)\)')
RE_HIDDEN = re.compile(r'Hidden\.(call|field)\(\s*([A-Za-z_][\w.]*)\.class,\s*[^,]+,\s*"(\w+)"')
RE_VAR_CALL = re.compile(r'\b(\w+)\s*\.\s*(getMethod|getDeclaredMethod|getField|getDeclaredField)\s*\(\s*"(\w+)"')
RE_ANY_CALL = re.compile(r'\.\s*(getMethod|getDeclaredMethod|getField|getDeclaredField)\s*\(\s*"(\w+)"')
RE_ASSIGN = re.compile(r'\b(\w+)\s*=\s*(?:Class\.forName\(\s*"([^"]+)"\s*\)|([A-Za-z_][\w.]*)\s*\.\s*class)\s*;')


def resolve_simple(name, imports, wildcards, resolver):
    """A class name as written in a source file, to its binary name, when the jar or the dex has it."""
    if '.' in name:
        parts = name.split('.')
        if parts[0][:1].islower():                    # a package name: android.os.IBinder
            return name.replace('.', '/')
        outer = resolve_simple(parts[0], imports, wildcards, resolver)
        return None if outer is None else '$'.join([outer] + parts[1:])
    for fq in imports:
        if fq.endswith('.' + name):
            return fq.replace('.', '/')
    for pkg in wildcards:
        cand = pkg.replace('.', '/') + '/' + name
        if resolver.known(cand) or cand in resolver.dex_names:
            return cand
    if resolver.known('java/lang/' + name):
        return 'java/lang/' + name
    matches = [n for n in resolver.dex_names if n == name or n.endswith('/' + name)]
    return matches[0] if len(matches) == 1 else None


def member_kind(method):
    if method == 'getDeclaredConstructor':
        return 'constructor'
    return 'method' if 'Method' in method else 'field'


def split_member_args(args):
    """'"get", String.class' -> ('get', 'String.class'): the member name is the first string argument."""
    m = re.match(r'\s*"(\w+)"\s*(?:,\s*(.*))?$', args, re.S)
    return (m.group(1), (m.group(2) or '').strip()) if m else (None, args.strip())


def ctor_desc(args, imports, wildcards, resolver):
    """The descriptor of a constructor from its parameter list text; '?' where a parameter is not a class literal."""
    params = param_descriptors(args, imports, wildcards, resolver) if args else ''
    return '(' + (params if params is not None else '?') + ')V'


def scan_sources(src_root, resolver):
    """Reflection calls in the sources: (kind, owner or None, member name or None, argument text, file, line).

    Each file is read whole, so a call split over lines is found; the line is the line where the call starts."""
    found = []
    for dirpath, _dirs, files in os.walk(src_root):
        for fn in sorted(files):
            if not fn.endswith('.java'):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, src_root)
            with open(path, encoding='utf-8') as f:
                text = f.read()

            def line_no(pos):
                return text.count('\n', 0, pos) + 1

            imports, wildcards = [], []
            for line in text.split('\n'):
                m = RE_IMPORT.match(line)
                if m and not m.group(1):
                    (wildcards if m.group(3) else imports).append(m.group(2))
            assigns = {}
            for m in RE_ASSIGN.finditer(text):
                if m.group(2):
                    owner = m.group(2).replace('.', '/')
                else:
                    owner = resolve_simple(m.group(3), imports, wildcards, resolver)
                assigns.setdefault(m.group(1), []).append((m.start(), owner))
            for m in RE_FORNAME.finditer(text):
                found.append(('class', m.group(1).replace('.', '/'), None, '', rel, line_no(m.start())))
            for m in RE_FORNAME_CALL.finditer(text):
                kind = member_kind(m.group(2))
                name, rest = split_member_args(m.group(3)) if kind != 'constructor' else (None, m.group(3).strip())
                if kind == 'constructor':
                    rest = ctor_desc(rest, imports, wildcards, resolver)
                found.append((kind, m.group(1).replace('.', '/'), name, rest, rel, line_no(m.start())))
            for m in RE_CLASS_CALL.finditer(text):
                kind = member_kind(m.group(2))
                owner = resolve_simple(m.group(1), imports, wildcards, resolver)
                name, rest = split_member_args(m.group(3)) if kind != 'constructor' else (None, m.group(3).strip())
                if kind == 'constructor':
                    rest = ctor_desc(rest, imports, wildcards, resolver)
                found.append((kind, owner, name, rest, rel, line_no(m.start())))
            for m in RE_HIDDEN.finditer(text):
                owner = resolve_simple(m.group(2), imports, wildcards, resolver)
                found.append(('method' if m.group(1) == 'call' else 'field', owner, m.group(3), '', rel,
                              line_no(m.start())))
            for m in RE_VAR_CALL.finditer(text):
                if m.group(1) == 'class':
                    continue
                prior = [o for (at, o) in assigns.get(m.group(1), []) if at <= m.start()]
                found.append((member_kind(m.group(2)), prior[-1] if prior else None, m.group(3), '', rel,
                              line_no(m.start())))
            for m in RE_ANY_CALL.finditer(text):
                before = text[:m.start()].rstrip()
                if before.endswith(')') and not before.endswith('")') and not RE_FORNAME_CALL.search(
                        text[max(0, m.start() - 200):m.end()]):
                    found.append((member_kind(m.group(1)), None, m.group(2), '', rel, line_no(m.start())))
    return found


def param_descriptors(args, imports, wildcards, resolver):
    """'long.class, String.class' -> '(JLjava/lang/String;)'-style parameter text, or None if not all are classes."""
    out = []
    for a in [x.strip() for x in args.split(',') if x.strip()]:
        f = re.match(r'Class\.forName\(\s*"([^"]+)"\s*\)?$', a)   # the call's ')' may be cut by the scan
        if f:
            out.append('L' + f.group(1).replace('.', '/') + ';')
            continue
        m = re.match(r'([A-Za-z_][\w.]*)\.class$', a)
        if not m:
            return None
        n = m.group(1)
        if n in PRIMITIVES:
            out.append(PRIMITIVES[n])
            continue
        cls = resolve_simple(n, imports, wildcards, resolver)
        if cls is None:
            return None
        out.append('L' + cls + ';')
    return ''.join(out)


def reference_tag(kind, owner, name, desc, ref_methods, ref_fields, ref_jar, have_ref):
    """Whether the descriptor is the one the working product's build used: same, different, or not there."""
    if not have_ref or '?' in desc:
        return 'not checked'
    is_field = kind == 'field'
    known = set(ref_fields.get((owner, name), set())) if is_field else set(ref_methods.get((owner, name), set()))
    if ref_jar is not None and ref_jar.has(owner):
        info = ref_jar.info(owner)
        known |= {d for (n, d) in info['fields' if is_field else 'methods'] if n == name}
    if not known:
        return 'no such member in the reference build'
    if desc in known or desc.endswith('?'):
        return 'same' if desc in known else 'not checked'
    return 'DIFFERENT, reference build has ' + ', '.join(sorted(known))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--jar', required=True)
    ap.add_argument('--dex', action='append', required=True)
    ap.add_argument('--src', required=True)
    ap.add_argument('--ref-dex')
    ap.add_argument('--ref-jar', help='a hidden jar of a reference build, read only, for the descriptors of reflected members')
    a = ap.parse_args()

    res = Resolver(JarClasses(a.jar), [load_dex(p) for p in a.dex])
    dexes = [load_dex(p) for p in a.dex]

    hidden_classes = set()
    for dex in dexes:
        for t in dex.types:
            if binary(t) and not res.known(binary(t)) and binary(t) not in res.dex_classes:
                hidden_classes.add(binary(t))

    method_rows, field_rows = [], []
    seen_m, seen_f = set(), set()
    for dex in dexes:
        for cls, name, desc in dex.method_refs:
            if binary(cls) is None or (cls, name, desc) in seen_m:
                continue
            seen_m.add((cls, name, desc))
            state, where = res.lookup(binary(cls), name, desc, 'method')
            if state != 'found':
                method_rows.append((binary(cls), name, desc, state, where))
        for cls, name, typ in dex.field_refs:
            if binary(cls) is None or (cls, name, typ) in seen_f:
                continue
            seen_f.add((cls, name, typ))
            state, where = res.lookup(binary(cls), name, typ, 'field')
            if state != 'found':
                field_rows.append((binary(cls), name, typ, state, where))

    overrides = []
    for dex in dexes:
        for cls, info in sorted(dex.classes.items()):
            hid = res.hidden_supertype(cls)
            if hid is None:
                continue
            for name, desc in sorted(info['methods']):
                if name not in ('<init>', '<clinit>'):
                    overrides.append((cls, name, desc, hid))

    ref_jar = JarClasses(a.ref_jar) if a.ref_jar else None
    ref_methods, ref_fields = {}, {}
    if a.ref_dex:
        ref = load_dex(a.ref_dex)
        for cls, name, desc in ref.method_refs:
            if binary(cls):
                ref_methods.setdefault((binary(cls), name), set()).add(desc)
        for cls, name, typ in ref.field_refs:
            if binary(cls):
                ref_fields.setdefault((binary(cls), name), set()).add(typ)

    # reflection: each name is looked up in the jar first; a public member is not a hidden one
    members = {}         # (kind, owner, name, desc) -> sources
    reflected_classes = {}
    public_reflect = []
    unresolved = []
    for kind, owner, name, args, rel, line in scan_sources(a.src, res):
        where = '%s:%d' % (rel, line)
        if kind == 'class':
            if owner and not res.known(owner):
                reflected_classes.setdefault(owner, set()).add('reflection ' + where)
            continue
        if owner is None:
            unresolved.append((kind, name, args, where))
            continue
        if owner in res.dex_classes:                  # our own class: not hidden
            continue
        if kind == 'constructor':
            members.setdefault(('constructor', owner, '<init>', args), set()).add('reflection ' + where)
            continue
        imports, wildcards = [], []
        with open(os.path.join(a.src, rel), encoding='utf-8') as fh:
            for ln in fh:
                m = RE_IMPORT.match(ln)
                if m and not m.group(1):
                    (wildcards if m.group(3) else imports).append(m.group(2))
        table = ref_methods if kind == 'method' else ref_fields
        cands = set(table.get((owner, name), set()))
        if ref_jar is not None and ref_jar.has(owner):
            declared = ref_jar.info(owner)['methods' if kind == 'method' else 'fields']
            cands |= {d for (n, d) in declared if n == name}
        cands = sorted(cands)
        params = param_descriptors(args, imports, wildcards, res) if (kind == 'method' and args) else ''
        if kind == 'method' and params is not None and args:
            cands = [d for d in cands if d.startswith('(' + params + ')')]
        if kind == 'method' and params is None:
            cands = []
        jar_public = False
        if res.jar.has(owner) and kind == 'method' and cands:
            jar_public = any(res.lookup(owner, name, d, 'method')[0] == 'found' for d in cands)
        elif res.jar.has(owner) and kind == 'method' and not cands and params is not None:
            jar_public = any(n == name and d.startswith('(' + params + ')') for (n, d) in
                             (res.jar.info(owner)['methods'] if res.jar.info(owner) else set()))
        if jar_public:
            public_reflect.append((kind, owner, name, args, where))
            continue
        if not cands:
            key = (kind, owner, name, '(' + params + ')?' if params else '?')
            members.setdefault(key, set()).add('reflection ' + where + ' (descriptor not in ref dex)')
            continue
        for d in cands:
            members.setdefault((kind, owner, name, d), set()).add('reflection ' + where)

    # dex references that the jar does not declare
    for dex in dexes:
        for cls, name, desc in dex.method_refs:
            c = binary(cls)
            if c is None:
                continue
            state, where_hidden = res.lookup(c, name, desc, 'method')
            if state != 'found':
                tag = 'owner hidden' if where_hidden == c else (
                    'inherits from hidden ' + where_hidden if state == 'hidden' else 'missing in jar')
                members.setdefault(('method', c, name, desc), set()).add('dex ' + os.path.basename(dex.origin) + ' (' + tag + ')')
        for cls, name, typ in dex.field_refs:
            c = binary(cls)
            if c is None:
                continue
            state, where_hidden = res.lookup(c, name, typ, 'field')
            if state != 'found':
                tag = 'owner hidden' if where_hidden == c else (
                    'inherits from hidden ' + where_hidden if state == 'hidden' else 'missing in jar')
                members.setdefault(('field', c, name, typ), set()).add('dex ' + os.path.basename(dex.origin) + ' (' + tag + ')')

    annotations = sorted(c for c in hidden_classes if c.startswith('dalvik/annotation/'))
    classes = sorted(set(c for c in hidden_classes if not c.startswith('dalvik/annotation/')) | set(reflected_classes))

    out = []
    p = out.append
    p('# Hidden members: everything the dex and the sources reach that android.jar does not declare.')
    p('# One line a member. Descriptors are dex forms (see hidden.py). Generated; versions.md compares them.')
    p('# jar: %s   dex: %s   sources: reflection read from the source tree' % (
        os.path.basename(a.jar), ', '.join(os.path.basename(x) for x in a.dex)))
    p('')
    p('## classes (hidden types: not in the jar, not defined in the dex)')
    for c in classes:
        srcs = '  ' + '; '.join(sorted(reflected_classes[c])) if c in reflected_classes else ''
        p('C L%s;%s' % (c, srcs))
    p('')
    p('## members (methods, constructors, fields); reference build = the reference dex and jar, when given')
    order = {'method': 0, 'constructor': 1, 'field': 2, 'class': 3}
    for key in sorted(members, key=lambda k: (k[1], order[k[0]], k[2], k[3])):
        kind, owner, name, desc = key
        if kind == 'class':
            continue
        if name == '<init>':
            kind = 'constructor'
        srcs = '; '.join(sorted(members[key]))
        tag = reference_tag(kind, owner, name, desc, ref_methods, ref_fields, ref_jar, a.ref_dex is not None)
        if kind == 'field':
            p('F L%s;->%s:%s  %s  [reference build: %s]' % (owner, name, desc, srcs, tag))
        elif kind == 'constructor':
            p('K L%s;-><init>%s  %s  [reference build: %s]' % (owner, desc, srcs, tag))
        else:
            p('M L%s;->%s%s  %s  [reference build: %s]' % (owner, name, desc, srcs, tag))
    p('')
    p('## overrides (methods of our classes whose supertype is hidden; the phone calls them back)')
    for cls, name, desc, hid in sorted(overrides):
        p('O L%s;->%s%s  [of L%s;]' % (cls, name, desc, hid))
    p('')
    p('## annotation types (compiler metadata; not called, not counted)')
    for c in annotations:
        p('A L%s;' % c)
    p('')
    p('## reflection on public members (in the jar; checked, not hidden)')
    for kind, owner, name, args, where in sorted(public_reflect):
        p('P %s L%s;->%s(%s)  %s' % (kind, owner, name, args or '', where))
    p('')
    p('## reflection with an owner that the source does not show (runtime class of a Process, and similar)')
    for kind, name, args, where in sorted(unresolved):
        p('U %s %s  %s' % (kind, name or '', where))
    p('')
    n_members = len([k for k in members if k[0] != 'class'])
    counts = [('hidden classes', len(classes)), ('hidden members', n_members), ('overrides', len(overrides)),
              ('public reflection', len(public_reflect)), ('annotation types', len(annotations)),
              ('unresolved reflection', len(unresolved))]
    p('# summary: ' + ', '.join('%s %d' % kv for kv in counts))
    sys.stdout.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    sys.exit(main())

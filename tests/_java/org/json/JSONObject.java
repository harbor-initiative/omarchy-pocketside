// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Stand-in for the Android org.json of this name, for the tests on a computer only. It is never in a product build.
// It follows the Android behaviour the core relies on: a missing name throws, getString takes any value, and the
// text after the first value is not read.

package org.json;

import java.util.Iterator;
import java.util.LinkedHashMap;

public class JSONObject {
    public static final Object NULL = new Object() {
        public boolean equals(Object o) { return o == null || o == this; }
        public String toString() { return "null"; }
    };

    private final LinkedHashMap<String, Object> map = new LinkedHashMap<>();

    public JSONObject() { }

    public JSONObject(String text) throws JSONException {
        Object v = new Parser(text).value();
        if (!(v instanceof JSONObject)) throw new JSONException("not an object");
        map.putAll(((JSONObject) v).map);
    }

    public JSONObject put(String name, Object value) throws JSONException {
        if (name == null) throw new JSONException("name is null");
        if (value == null) map.remove(name);
        else map.put(name, value);
        return this;
    }

    public boolean has(String name) { return map.containsKey(name); }

    public boolean isNull(String name) {
        Object v = map.get(name);
        return v == null || v == NULL;
    }

    public Iterator<String> keys() { return map.keySet().iterator(); }

    public int length() { return map.size(); }

    public Object get(String name) throws JSONException {
        Object v = map.get(name);
        if (v == null) throw new JSONException("no value for " + name);
        return v;
    }

    public Object opt(String name) { return map.get(name); }

    public String getString(String name) throws JSONException {
        Object v = get(name);
        if (v == NULL) throw new JSONException("value for " + name + " is null");
        return v.toString();
    }

    public String optString(String name, String fallback) {
        Object v = map.get(name);
        return v == null || v == NULL ? fallback : v.toString();
    }

    public long getLong(String name) throws JSONException {
        Object v = get(name);
        if (v instanceof Number) return ((Number) v).longValue();
        if (v instanceof String) {
            try { return Long.parseLong((String) v); }
            catch (NumberFormatException e) { throw new JSONException("not a number: " + name); }
        }
        throw new JSONException("not a number: " + name);
    }

    public int getInt(String name) throws JSONException { return (int) getLong(name); }

    public long optLong(String name, long fallback) {
        Object v = map.get(name);
        if (v instanceof Number) return ((Number) v).longValue();
        if (v instanceof String) {
            try { return Long.parseLong((String) v); } catch (NumberFormatException e) { return fallback; }
        }
        return fallback;
    }

    public int optInt(String name, int fallback) { return (int) optLong(name, fallback); }

    public boolean optBoolean(String name, boolean fallback) {
        Object v = map.get(name);
        if (v instanceof Boolean) return (Boolean) v;
        if (v instanceof String) {
            if ("true".equalsIgnoreCase((String) v)) return true;
            if ("false".equalsIgnoreCase((String) v)) return false;
        }
        return fallback;
    }

    public JSONArray optJSONArray(String name) {
        Object v = map.get(name);
        return v instanceof JSONArray ? (JSONArray) v : null;
    }

    public JSONObject optJSONObject(String name) {
        Object v = map.get(name);
        return v instanceof JSONObject ? (JSONObject) v : null;
    }

    public String optString(String name) { return optString(name, ""); }

    public boolean optBoolean(String name) { return optBoolean(name, false); }

    public int optInt(String name) { return optInt(name, 0); }

    public long optLong(String name) { return optLong(name, 0L); }

    public JSONObject optJSONObject(String name, JSONObject fallback) {
        JSONObject o = optJSONObject(name);
        return o == null ? fallback : o;
    }

    public Object remove(String name) { return map.remove(name); }

    public String toString() {
        StringBuilder b = new StringBuilder("{");
        boolean first = true;
        for (String k : map.keySet()) {
            if (!first) b.append(',');
            first = false;
            JSON.quote(b, k);
            b.append(':');
            JSON.write(b, map.get(k));
        }
        return b.append('}').toString();
    }

    /** The reader shared with JSONArray. */
    static final class Parser {
        private final String s;
        private int at;

        Parser(String s) { this.s = s; }

        Object value() throws JSONException {
            skip();
            char c = peek();
            if (c == '{') return object();
            if (c == '[') return array();
            if (c == '"') return string();
            return literal();
        }

        private JSONObject object() throws JSONException {
            JSONObject o = new JSONObject();
            at++;
            skip();
            if (peek() == '}') { at++; return o; }
            while (true) {
                skip();
                if (peek() != '"') throw new JSONException("name expected");
                String name = string();
                skip();
                if (peek() != ':') throw new JSONException("colon expected");
                at++;
                o.put(name, value());
                skip();
                char c = next();
                if (c == '}') return o;
                if (c != ',') throw new JSONException("comma expected");
            }
        }

        private JSONArray array() throws JSONException {
            JSONArray a = new JSONArray();
            at++;
            skip();
            if (peek() == ']') { at++; return a; }
            while (true) {
                a.put(value());
                skip();
                char c = next();
                if (c == ']') return a;
                if (c != ',') throw new JSONException("comma expected");
            }
        }

        private String string() throws JSONException {
            at++;
            StringBuilder b = new StringBuilder();
            while (true) {
                char c = next();
                if (c == '"') return b.toString();
                if (c != '\\') { b.append(c); continue; }
                char e = next();
                switch (e) {
                    case '"': case '\\': case '/': b.append(e); break;
                    case 'b': b.append('\b'); break;
                    case 'f': b.append('\f'); break;
                    case 'n': b.append('\n'); break;
                    case 'r': b.append('\r'); break;
                    case 't': b.append('\t'); break;
                    case 'u':
                        if (at + 4 > s.length()) throw new JSONException("bad escape");
                        try { b.append((char) Integer.parseInt(s.substring(at, at + 4), 16)); }
                        catch (NumberFormatException x) { throw new JSONException("bad escape"); }
                        at += 4;
                        break;
                    default: throw new JSONException("bad escape");
                }
            }
        }

        private Object literal() throws JSONException {
            int start = at;
            while (at < s.length() && ",:]}".indexOf(s.charAt(at)) < 0 && !Character.isWhitespace(s.charAt(at))) at++;
            String t = s.substring(start, at);
            if (t.equals("true")) return Boolean.TRUE;
            if (t.equals("false")) return Boolean.FALSE;
            if (t.equals("null")) return NULL;
            if (t.isEmpty()) throw new JSONException("value expected");
            try { return Integer.parseInt(t); } catch (NumberFormatException e1) { }
            try { return Long.parseLong(t); } catch (NumberFormatException e2) { }
            try { return Double.parseDouble(t); }
            catch (NumberFormatException e3) { throw new JSONException("bad value"); }
        }

        private void skip() { while (at < s.length() && Character.isWhitespace(s.charAt(at))) at++; }

        private char peek() throws JSONException {
            if (at >= s.length()) throw new JSONException("end of text");
            return s.charAt(at);
        }

        private char next() throws JSONException {
            if (at >= s.length()) throw new JSONException("end of text");
            return s.charAt(at++);
        }
    }
}

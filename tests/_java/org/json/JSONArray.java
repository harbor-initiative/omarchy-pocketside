// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Stand-in for the Android org.json of this name, for the tests on a computer only. It is never in a product build.

package org.json;

import java.util.ArrayList;
import java.util.Collection;

public class JSONArray {
    private final ArrayList<Object> list = new ArrayList<>();

    public JSONArray() { }

    public JSONArray(Collection<?> values) {
        for (Object v : values) list.add(v == null ? JSONObject.NULL : v);
    }

    public JSONArray(String text) throws JSONException {
        Object v = new JSONObject.Parser(text).value();
        if (!(v instanceof JSONArray)) throw new JSONException("not an array");
        list.addAll(((JSONArray) v).list);
    }

    public JSONArray put(Object value) {
        list.add(value == null ? JSONObject.NULL : value);
        return this;
    }

    public int length() { return list.size(); }

    public Object get(int i) throws JSONException {
        if (i < 0 || i >= list.size()) throw new JSONException("no value at " + i);
        return list.get(i);
    }

    public Object opt(int i) { return i < 0 || i >= list.size() ? null : list.get(i); }

    public String getString(int i) throws JSONException {
        Object v = get(i);
        if (v == JSONObject.NULL) throw new JSONException("value at " + i + " is null");
        return v.toString();
    }

    public String optString(int i, String fallback) {
        Object v = opt(i);
        return v == null || v == JSONObject.NULL ? fallback : v.toString();
    }

    public String optString(int i) { return optString(i, ""); }

    public int optInt(int i) {
        Object v = opt(i);
        if (v instanceof Number) return ((Number) v).intValue();
        try { return v == null ? 0 : Integer.parseInt(v.toString()); } catch (NumberFormatException e) { return 0; }
    }

    public boolean optBoolean(int i) {
        Object v = opt(i);
        return v instanceof Boolean && (Boolean) v;
    }

    public JSONObject optJSONObject(int i) {
        Object v = opt(i);
        return v instanceof JSONObject ? (JSONObject) v : null;
    }

    public JSONArray optJSONArray(int i) {
        Object v = opt(i);
        return v instanceof JSONArray ? (JSONArray) v : null;
    }

    public String toString() {
        StringBuilder b = new StringBuilder("[");
        for (int i = 0; i < list.size(); i++) {
            if (i > 0) b.append(',');
            JSON.write(b, list.get(i));
        }
        return b.append(']').toString();
    }
}

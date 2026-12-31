// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// The class loader of the tests on a computer: the program's classes come from the jar named by the pk.core
// property, and an option's dex file is added by its path, as the phone's class loader does. Never in a product build.

import java.io.File;
import java.net.MalformedURLException;
import java.net.URL;
import java.net.URLClassLoader;

public final class PathLoader extends URLClassLoader {
    public PathLoader(ClassLoader parent) {
        super(new URL[] {coreUrl()}, parent);
    }

    private static URL coreUrl() {
        try {
            return new File(System.getProperty("pk.core")).toURI().toURL();
        } catch (MalformedURLException e) {
            throw new IllegalStateException(e);
        }
    }

    public void addDexPath(String path) throws MalformedURLException {
        addURL(new File(path).toURI().toURL());
    }
}

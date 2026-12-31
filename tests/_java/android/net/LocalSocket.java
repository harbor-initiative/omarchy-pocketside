// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// Stand-in for the Android class of this name, for the tests on a computer only. It is never in a product build.
package android.net;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/** Local sockets do not exist on a computer: a connect always fails, so the screen server finds nothing there. */
public class LocalSocket implements java.io.Closeable {
    public void connect(LocalSocketAddress address) throws IOException {
        throw new IOException("no local sockets in the tests");
    }

    public InputStream getInputStream() throws IOException { throw new IOException("not connected"); }

    public OutputStream getOutputStream() throws IOException { throw new IOException("not connected"); }

    public void shutdownInput() throws IOException { }

    public void shutdownOutput() throws IOException { }

    public void close() throws IOException { }
}

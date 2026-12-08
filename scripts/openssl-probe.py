import ctypes, http.server, json, os, ssl, sys
crypto = ctypes.CDLL('libcrypto.so.3')
crypto.OpenSSL_version.argtypes = [ctypes.c_int]
crypto.OpenSSL_version.restype = ctypes.c_char_p
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        result = dict(pid=os.getpid(), openssl=crypto.OpenSSL_version(0).decode(),
                      python_ssl=ssl.OPENSSL_VERSION)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())
http.server.HTTPServer(('127.0.0.1',int(sys.argv[1])),Handler).serve_forever()

const http = require('node:http');
const crypto = require('node:crypto');
crypto.createHash('sha256').update('local lab').digest('hex');
http.createServer((req, res) => {
  res.setHeader('Content-Type', 'application/json');
  res.end(JSON.stringify({pid:process.pid,node:process.version,
    openssl:process.versions.openssl,execPath:process.execPath,
    node_shared_openssl:process.config.variables.node_shared_openssl}));
}).listen(Number(process.argv[2]), '127.0.0.1');

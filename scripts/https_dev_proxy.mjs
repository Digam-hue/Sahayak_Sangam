import { readFileSync } from "node:fs";
import https from "node:https";
import http from "node:http";
import net from "node:net";

const CERT_DIR = "/tmp/sangam-https";
const LISTEN_PORT = 5443;
const TARGET_HOST = "127.0.0.1";
const TARGET_PORT = 5173;

const options = {
  key: readFileSync(`${CERT_DIR}/key.pem`),
  cert: readFileSync(`${CERT_DIR}/cert.pem`),
};

const server = https.createServer(options, (req, res) => {
  const proxyReq = http.request(
    {
      hostname: TARGET_HOST,
      port: TARGET_PORT,
      path: req.url,
      method: req.method,
      headers: { ...req.headers, host: req.headers.host || `${TARGET_HOST}:${TARGET_PORT}` },
    },
    (proxyRes) => {
      res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
      proxyRes.pipe(res, { end: true });
    }
  );
  proxyReq.on("error", (err) => {
    res.writeHead(502);
    res.end(`Proxy error: ${err.message}`);
  });
  req.pipe(proxyReq, { end: true });
});

server.on("upgrade", (req, clientSocket, head) => {
  const targetSocket = net.connect(TARGET_PORT, TARGET_HOST, () => {
    let headerLines = `${req.method} ${req.url} HTTP/${req.httpVersion}\r\n`;
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      headerLines += `${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}\r\n`;
    }
    headerLines += "\r\n";
    targetSocket.write(headerLines);
    if (head && head.length > 0) targetSocket.write(head);
    targetSocket.pipe(clientSocket);
    clientSocket.pipe(targetSocket);
  });
  targetSocket.on("error", () => clientSocket.destroy());
  clientSocket.on("error", () => targetSocket.destroy());
});

server.listen(LISTEN_PORT, "0.0.0.0", () => {
  console.log(`HTTPS dev proxy listening on https://0.0.0.0:${LISTEN_PORT} -> http://${TARGET_HOST}:${TARGET_PORT}`);
});

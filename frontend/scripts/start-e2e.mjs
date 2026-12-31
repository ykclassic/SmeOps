import { createServer } from "node:http";
import { spawn } from "node:child_process";

const HOST = "127.0.0.1";
const BACKEND_PORT = 4010;
const FRONTEND_PORT = 3000;
const ACCOUNT_TOKEN = "e2e-account-token-only";
const workspaces = [
  { tenant_id: "tenant-a", business_id: "SME-0000000001", business_name: "E2E Studio Alpha", status: "active", role: "owner" },
  { tenant_id: "tenant-b", business_id: "SME-0000000002", business_name: "E2E Studio Beta", status: "active", role: "owner" },
];

function send(response, status, payload) {
  response.writeHead(status, { "content-type": "application/json", "cache-control": "no-store" });
  response.end(JSON.stringify(payload));
}

async function readBody(request) {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  if (!chunks.length) return {};
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    return null;
  }
}

const backend = createServer(async (request, response) => {
  const url = new URL(request.url ?? "/", `http://${HOST}:${BACKEND_PORT}`);
  const path = url.pathname.replace(/^\\/+|\\/+$/g, "");
  const method = request.method ?? "GET";
  const authorization = request.headers.authorization ?? "";
  const token = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  const body = method === "GET" ? {} : await readBody(request);

  if (body === null) return send(response, 400, { detail: "Invalid JSON" });

  if (path === "auth/login" && method === "POST") {
    if (body.email !== "e2e.owner@example.test" || body.password !== "E2E-only-password-123") {
      return send(response, 401, { detail: "Invalid test credentials" });
    }
    return send(response, 200, { access_token: ACCOUNT_TOKEN, token_type: "bearer" });
  }

  if (path === "auth/register" && method === "POST") {
    return send(response, 409, { detail: "Registration is not part of this E2E fixture" });
  }

  if (path === "auth/workspaces" && method === "GET") {
    if (token !== ACCOUNT_TOKEN) return send(response, 401, { detail: "Account token required" });
    return send(response, 200, workspaces);
  }

  if (path === "auth/workspaces" && method === "POST") {
    if (token !== ACCOUNT_TOKEN) return send(response, 401, { detail: "Account token required" });
    const name = typeof body.business_name === "string" ? body.business_name.trim() : "";
    if (name.length < 2 || name.length > 160) return send(response, 422, { detail: "Invalid business name" });
    const nextNumber = workspaces.length + 1;
    const created = {
      tenant_id: `tenant-${nextNumber}`,
      business_id: `SME-${String(nextNumber).padStart(10, "0")}`,
      business_name: name,
      status: "active",
      role: "owner",
    };
    workspaces.push(created);
    return send(response, 201, created);
  }

  if (path === "auth/select-workspace" && method === "POST") {
    if (token !== ACCOUNT_TOKEN) return send(response, 401, { detail: "Account token required" });
    const selected = workspaces.find((workspace) => workspace.tenant_id === body.tenant_id);
    if (!selected) return send(response, 404, { detail: "Workspace not found" });
    return send(response, 200, { access_token: `e2e-workspace-token:${selected.tenant_id}`, token_type: "bearer" });
  }

  if (path === "auth/me" && method === "GET") {
    const tenantId = token.startsWith("e2e-workspace-token:") ? token.slice("e2e-workspace-token:".length) : "";
    const selected = workspaces.find((workspace) => workspace.tenant_id === tenantId);
    if (!selected) return send(response, 401, { detail: "Workspace token required" });
    return send(response, 200, {
      id: `owner-${selected.tenant_id}`,
      tenant_id: selected.tenant_id,
      business_id: selected.business_id,
      business_name: selected.business_name,
      email: "e2e.owner@example.test",
      role: "owner",
    });
  }

  const tenantId = token.startsWith("e2e-workspace-token:") ? token.slice("e2e-workspace-token:".length) : "";
  const selected = workspaces.find((workspace) => workspace.tenant_id === tenantId);
  if (!selected) return send(response, 401, { detail: "Workspace token required" });

  if (path === "account/lifecycle" && method === "GET") {
    return send(response, 200, { status: "active", tenant_id: selected.tenant_id });
  }
  if (path === "services" || path === "appointments" || path === "business-hours" || path === "whatsapp/conversations") {
    return send(response, 200, []);
  }
  if (path === "whatsapp/connection") return send(response, 200, null);
  if (path === "telegram/owner-link") return send(response, 200, { linked: false, status: "disconnected" });
  if (path === "telegram/booking-link") return send(response, 200, { connected: false, booking_link: null });
  return send(response, 404, { detail: "Not found" });
});

const frontend = spawn(
  process.platform === "win32" ? "npm.cmd" : "npm",
  ["run", "start", "--", "--hostname", HOST, "--port", String(FRONTEND_PORT)],
  {
    stdio: "inherit",
    env: {
      ...process.env,
      NODE_ENV: "production",
      SMEOPS_API_BASE_URL: `http://${HOST}:${BACKEND_PORT}`,
    },
  },
);

let shuttingDown = false;
function shutdown(code = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  frontend.kill("SIGTERM");
  backend.close(() => process.exit(code));
  setTimeout(() => process.exit(code), 5000).unref();
}

frontend.on("exit", (code) => shutdown(code ?? 1));
frontend.on("error", () => shutdown(1));
process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

backend.listen(BACKEND_PORT, HOST, () => {
  process.stdout.write(`Isolated SmeOps E2E backend listening on ${HOST}:${BACKEND_PORT}\\n`);
});

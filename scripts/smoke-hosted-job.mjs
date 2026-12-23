// Smoke test for a signed-in hosted job on a running backend.
// Usage:
//   PORTAD_TEST_TOKEN="<firebase-id-token>" node scripts/smoke-hosted-job.mjs
// Optional env:
//   PORTAD_API_URL="https://portad-backend-production.up.railway.app"
//   PORTAD_PACKAGE="tests/fixtures/minimal.portad"
import { readFile } from "node:fs/promises";

const apiUrl = (
  process.env.PORTAD_API_URL ?? "https://portad-backend-production.up.railway.app"
).replace(/\/$/, "");
const token = process.env.PORTAD_TEST_TOKEN;
const packagePath = process.env.PORTAD_PACKAGE ?? "tests/fixtures/minimal.portad";

if (!token) {
  console.error("PORTAD_TEST_TOKEN is not set. Export a Firebase ID token first.");
  process.exit(2);
}

const authHeaders = { Authorization: `Bearer ${token}` };

const form = new FormData();
form.set("source", "fixtures");
form.set("target", "huly");
form.set(
  "file",
  new Blob([await readFile(packagePath)], { type: "application/octet-stream" }),
  "minimal.portad",
);

const createdResponse = await fetch(`${apiUrl}/api/v1/jobs`, {
  method: "POST",
  headers: authHeaders,
  body: form,
});
if (!createdResponse.ok) {
  console.error("Upload failed:", createdResponse.status, await createdResponse.text());
  process.exit(1);
}
const created = await createdResponse.json();
console.log("Created job", created.id, "status", created.status);

let job = created;
for (let attempt = 0; attempt < 30; attempt += 1) {
  await new Promise((resolve) => setTimeout(resolve, 2000));
  const response = await fetch(`${apiUrl}/api/v1/jobs/${created.id}`, {
    headers: authHeaders,
  });
  if (!response.ok) {
    console.error("Job poll failed:", response.status, await response.text());
    process.exit(1);
  }
  job = await response.json();
  console.log("Job status", job.status, "stage", job.stage, "progress", job.progress);
  if (job.status === "succeeded" || job.status === "failed") break;
}

if (job.status !== "succeeded") {
  console.error("Job did not succeed:", job.status, job.error);
  process.exit(1);
}

const artifactResponse = await fetch(
  `${apiUrl}/api/v1/jobs/${created.id}/artifact`,
  { headers: authHeaders },
);
if (!artifactResponse.ok) {
  console.error(
    "Artifact download failed:",
    artifactResponse.status,
    await artifactResponse.text(),
  );
  process.exit(1);
}
const artifact = await artifactResponse.arrayBuffer();
console.log("Artifact", job.artifact_name, artifact.byteLength, "bytes");
console.log("Smoke test passed.");

// Runs functions of the OLD JavaScript app on given data, for comparing with the new Python app.
// Usage: node run.mjs <old source folder>   (the job comes as JSON on stdin: { module, calls: [{ fn, args }], store, env })
// "$env" in args is replaced by a fake Cloudflare env whose STORE is an in-memory map seeded from `store`.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const src = process.argv[2];
const job = JSON.parse(readFileSync(0, "utf8"));
const store = new Map(Object.entries(job.store || {}).map(([k, v]) => [k, typeof v === "string" ? v : JSON.stringify(v)]));
const STORE = {
  async get(k, type) {
    const v = store.get(k);
    if (v == null) return null;
    return type === "json" ? JSON.parse(v) : v;
  },
  async put(k, v) { store.set(k, v); },
  async delete(k) { store.delete(k); },
  async getWithMetadata(k) { return { value: store.get(k) ?? null, metadata: null }; },
};
const env = { STORE, ...(job.env || {}) };
const mod = await import(pathToFileURL(join(src, job.module)).href);
const out = [];
for (const call of job.calls) {
  const args = call.args.map((a) => (a === "$env" ? env : a));
  out.push(await mod[call.fn](...args));
}
process.stdout.write(JSON.stringify(out));

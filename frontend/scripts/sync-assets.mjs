// Copies the report figures and tables into public/ so the site always shows the latest results.
import { cpSync, mkdirSync, readdirSync } from "node:fs";
import { join } from "node:path";

const root = join(import.meta.dirname, "..", "..");
for (const [src, dst, ext] of [["report/figures", "public/figures", ".png"], ["report/tables", "public/tables", ".csv"]]) {
  mkdirSync(join(import.meta.dirname, "..", dst), { recursive: true });
  for (const f of readdirSync(join(root, src)).filter((f) => f.endsWith(ext)))
    cpSync(join(root, src, f), join(import.meta.dirname, "..", dst, f));
}
mkdirSync(join(import.meta.dirname, "..", "public/report"), { recursive: true });
cpSync(join(root, "final docs/NP_AAT_Report_Hybrid_FEC_ARQ.pdf"), join(import.meta.dirname, "..", "public/report/NP_AAT_Report_Hybrid_FEC_ARQ.pdf"));
console.log("assets synced");

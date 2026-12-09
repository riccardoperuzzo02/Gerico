// Per le prove del Worker in Node: i file .sql e .html importati dal Worker diventano testo, come fa Wrangler
import { readFile } from "node:fs/promises";

export async function load(url, context, nextLoad) {
  if (url.endsWith(".sql") || url.endsWith(".html")) {
    const testo = await readFile(new URL(url), "utf8");
    return { format: "module", source: "export default " + JSON.stringify(testo) + ";", shortCircuit: true };
  }
  return nextLoad(url, context);
}

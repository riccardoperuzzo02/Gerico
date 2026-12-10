// Un D1 finto per le prove del Worker: le stesse chiamate (prepare, bind, first, run, all, batch) sopra SQLite di Node
import { DatabaseSync } from "node:sqlite";

export function d1() {
  const db = new DatabaseSync(":memory:");
  const valori = (a) => a.map((v) => (v === undefined ? null : typeof v === "boolean" ? (v ? 1 : 0) : v));
  const riga = (r) => (r ? { ...r } : null);
  const istruzione = (sql, args = []) => ({
    bind: (...a) => istruzione(sql, a),
    async first(col) {
      const r = riga(db.prepare(sql).get(...valori(args)));
      return r && col ? r[col] : r;
    },
    async all() {
      return { success: true, results: db.prepare(sql).all(...valori(args)).map(riga) };
    },
    async run() {
      const s = db.prepare(sql);
      // come su D1: anche run() e batch() restituiscono le righe di una SELECT (o di un RETURNING)
      if (/\breturning\b/i.test(sql) || /^\s*(select|with)\b/i.test(sql)) return { success: true, results: s.all(...valori(args)).map(riga), meta: {} };
      const info = s.run(...valori(args));
      return { success: true, meta: { changes: Number(info.changes), last_row_id: Number(info.lastInsertRowid) } };
    }
  });
  const esegui = async (lista) => {
    db.exec("BEGIN");
    try {
      const out = [];
      for (const s of lista) out.push(await s.run());
      db.exec("COMMIT");
      return out;
    } catch (e) { db.exec("ROLLBACK"); throw e; }
  };
  // come su D1, i batch vanno uno alla volta: uno che arriva mentre un altro è in corso aspetta il suo turno
  let coda = Promise.resolve();
  return {
    prepare: (sql) => istruzione(sql),
    batch(lista) {
      const turno = coda.then(() => esegui(lista));
      coda = turno.catch(() => {});
      return turno;
    },
    sqlite: db
  };
}

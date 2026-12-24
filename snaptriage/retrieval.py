"""Versioned Markdown sections with multilingual embeddings and exact technical terms."""

import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from . import db

LIGHTWEIGHT = os.getenv("RUBI_LIGHTWEIGHT") == "1"
MODEL = "lexical-fa-v1" if LIGHTWEIGHT else "multilingual-MiniLM-L12-v2@e8f8c211:int8"
ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    root = Path(os.getenv("SNAPTRIAGE_ENCODER", ROOT / ".local/encoder"))
    tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=128)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(root / "model_quint8_avx2.onnx"),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    return tokenizer, session


def embed(text):
    if LIGHTWEIGHT:
        return [], 0
    import numpy as np

    tokenizer, session = encoder()
    tokens = tokenizer.encode(text)
    inputs = {
        "input_ids": tokens.ids,
        "attention_mask": tokens.attention_mask,
        "token_type_ids": tokens.type_ids,
    }
    features = session.run(
        None,
        {i.name: np.array([inputs[i.name]], dtype=np.int64) for i in session.get_inputs()},
    )[0]
    vector = features[0].mean(axis=0)
    return (vector / max(float(np.linalg.norm(vector)), 1e-8)).tolist(), len(tokens.ids)


def terms(text):
    return set(re.findall(r"[a-z][a-z0-9_/-]{2,}|\b[45]\d\d\b", text.lower())) - {
        "true",
        "false",
        "the",
        "get",
        "post",
    }


def sections(text):
    title = ""
    lines = []
    for line in text.splitlines():
        if re.match(r"^#{1,6} ", line):
            if lines and "".join(lines).strip():
                yield title, "\n".join(lines).strip()
            title, lines = line.lstrip("# "), []
        else:
            lines.append(line)
    if "".join(lines).strip():
        yield title, "\n".join(lines).strip()


def seed(root=ROOT / "knowledge_base"):
    catalog = json.loads((root / "catalog.json").read_text(encoding="utf8"))
    with db.connection() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(31350742)")
        cur.execute("SELECT 1 FROM pg_available_extensions WHERE name='vector'")
        if cur.fetchone() and not LIGHTWEIGHT:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
            cur.execute("""ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS vec public.vector(384)
                           GENERATED ALWAYS AS (embedding::public.vector(384)) STORED""")
        cur.execute("DELETE FROM product_documents WHERE NOT (id=ANY(%s))", (list(catalog),))
        count = total = 0
        for key, doc in catalog.items():
            body = (root / doc["path"]).read_text(encoding="utf8")
            fingerprint = hashlib.sha256(
                (MODEL + json.dumps(doc, sort_keys=True) + body).encode()
            ).hexdigest()
            cur.execute(
                "SELECT fingerprint FROM document_chunks WHERE doc_id=%s LIMIT 1",
                (key,),
            )
            row = cur.fetchone()
            if row and row["fingerprint"] == fingerprint:
                continue
            cur.execute(
                """INSERT INTO product_documents VALUES (%s,%s,%s,%s,%s) ON CONFLICT(id)
                        DO UPDATE SET version=EXCLUDED.version,title=EXCLUDED.title,url=EXCLUDED.url,body=EXCLUDED.body""",
                (key, doc["version"], doc["title"], doc["url"], body),
            )
            cur.execute("DELETE FROM document_chunks WHERE doc_id=%s", (key,))
            for i, (heading, passage) in enumerate(sections(body)):
                vector, tokens = embed(heading + "\n" + passage)
                cur.execute(
                    """INSERT INTO document_chunks(chunk_id,doc_id,version,title,url,body,codes,embedding,fingerprint)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        f"{key}:{doc['version']}:{i}",
                        key,
                        doc["version"],
                        heading,
                        doc["url"],
                        passage,
                        sorted(terms(passage)),
                        vector,
                        fingerprint,
                    ),
                )
                count += 1
                total += tokens
        if count:
            cur.execute(
                "INSERT INTO index_runs(model,chunks,tokens) VALUES (%s,%s,%s)",
                (MODEL, count, total),
            )


def search(job):
    image = job["observations"].get("image", {})
    log = job["log_text"][:4000]
    query = (
        job["description"]
        + "\n"
        + " ".join(f["quote"] for f in image.get("findings", []))[:1500]
        + "\n"
        + log
    )
    from . import usage

    with usage.local(job, MODEL) as counts:
        vector, counts["tokens"] = embed(query)
    query_terms = terms(query)
    with db.connection() as cur:
        cur.execute("""SELECT EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid='document_chunks'::regclass
                    AND attname='vec' AND NOT attisdropped) AS enabled""")
        if cur.fetchone()["enabled"] and not LIGHTWEIGHT:
            cur.execute(
                """SELECT chunk_id,doc_id,title,url,body,codes,
                           1-(vec OPERATOR(public.<=>) %s::public.vector) AS similarity FROM document_chunks""",
                (str(vector),),
            )
        else:
            cur.execute(
                "SELECT chunk_id,doc_id,title,url,body,codes,embedding FROM document_chunks"
            )
        rows = cur.fetchall()
    words = set(re.findall(r"[آ-ی]{3,}", job["description"]))
    words -= {"برای", "شده", "است", "بود", "های", "ولی", "روی", "این", "میشه"}
    for row in rows:
        similarity = row.pop("similarity", None)
        if LIGHTWEIGHT:
            row.pop("embedding")
            passage = set(re.findall(r"[آ-ی]{3,}", row["body"]))
            similarity = len(words & passage) / max(1, len(words))
        elif similarity is None:
            import numpy as np

            similarity = np.dot(vector, row.pop("embedding"))
        hits = query_terms.intersection(row.pop("codes"))
        title_terms = set(re.findall(r"[آ-ی]{3,}", row["title"]))
        title_boost = min(0.25, 0.12 * len(words & title_terms))
        row["score"] = round(float(similarity) + min(0.45, 0.15 * len(hits)) + title_boost, 5)
    return sorted(rows, key=lambda r: (-r["score"], r["chunk_id"]))[:3]

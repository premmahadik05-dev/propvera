"""PDF knowledge upload (page numbers, scanned/malformed/encrypted/wrong type) and embedding-based retrieval (test double, fallback, access filters)."""
import io

import pytest

from app import config, embeddings
from app.services import knowledge as kbsvc
from conftest import add_member, signup, world
from test_knowledge import ask, up


def pdf(pages: list[str]) -> bytes:
    """A minimal valid text PDF, one page per string ('' = a page with no text, like a scanned page)."""
    objs, kids = [], []
    n = 3 + len(pages) * 2
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(("<< /Type /Pages /Kids [" + " ".join(f"{3 + i * 2} 0 R" for i in range(len(pages))) + f"] /Count {len(pages)} >>").encode())
    for i, text in enumerate(pages):
        pid, cid = 3 + i * 2, 4 + i * 2
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {cid} 0 R /Resources << /Font << /F1 {n} 0 R >> >> >>".encode())
        stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET".encode() if text else b""
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs):
        offs.append(len(out)); out += f"{i + 1} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF".encode()


def upl(api, name, data, ctype="application/pdf", **form):
    return api.post("/api/knowledge/documents", files={"file": (name, data, ctype)}, data=form)


def test_pdf_pages_are_preserved_and_cited(client):
    o = signup(client)
    r = upl(o, "rules.pdf", pdf(["Page one covers parking rules for residents and guests.", "Page two explains the boiler room key procedure at the front desk."]))
    assert r.status_code == 201 and r.json()["page_count"] == 2 and r.json()["file_type"] == "pdf" and r.json()["extraction_note"] == ""
    hit = ask(o, "boiler room key")["results"][0]
    assert hit["page"] == 2 and "front desk" in hit["text"] and hit["document"] == "rules"
    assert ask(o, "parking guests")["results"][0]["page"] == 1


def test_scanned_pdf_is_reported_not_silently_empty(client):
    o = signup(client)
    r = upl(o, "scan.pdf", pdf(["", ""]))
    assert r.status_code == 422 and "scanned" in r.json()["detail"] and "OCR is not supported" in r.json()["detail"]
    assert o.get("/api/knowledge/documents").json()["items"] == []


def test_partly_scanned_pdf_is_indexed_with_a_visible_note(client):
    o = signup(client)
    r = upl(o, "mixed.pdf", pdf(["Roof access needs two people present at all times.", "", ""])).json()
    assert r["page_count"] == 1 and "2 of 3 pages" in r["extraction_note"] and "page(s) 2, 3" in r["extraction_note"]


def test_bad_pdfs_are_rejected_with_reasons(client):
    o = signup(client)
    good = pdf(["Some perfectly ordinary text on a page of the PDF file."])
    assert upl(o, "x.pdf", b"not a pdf at all, just text" * 5).status_code == 422
    assert upl(o, "x.pdf", good[:60]).status_code == 422                      # truncated / malformed
    assert upl(o, "x.pdf", good, "image/png").status_code == 422              # wrong MIME
    assert upl(o, "x.pdf", b"%PDF-1.4\n" + b"\x00" * 200).status_code == 422  # garbage after the header
    assert upl(o, "x.pdf", b"%PDF-1.4 " + b"a" * (6 * 1024 * 1024)).status_code == 422
    assert upl(o, "x.pdf", good).status_code == 201


def test_encrypted_pdf_is_rejected(client):
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf(["Secret text that is long enough to count as text."]))))
    w.encrypt("pw", algorithm="RC4-128")
    b = io.BytesIO(); w.write(b)
    r = upl(signup(client), "enc.pdf", b.getvalue())
    assert r.status_code == 422 and "password" in r.json()["detail"]


def test_pdf_documents_follow_property_access_and_deletion(client):
    o = signup(client)
    ids = world(o)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    d = upl(o, "elm.pdf", pdf(["Elm Court generator test happens every Monday morning at nine."]), property_id=str(p2["id"])).json()
    pm = add_member(o, "property_manager", property_ids=[ids["property"]])
    assert ask(pm, "generator monday")["results"] == []
    assert len(ask(o, "generator monday")["results"]) == 1
    o.delete(f"/api/knowledge/documents/{d['id']}")
    assert ask(o, "generator monday")["results"] == []


# ------------------------------------------------------------------ embeddings (test double: proves plumbing, NOT semantic quality)
@pytest.fixture
def double(monkeypatch):
    monkeypatch.setattr(config, "EMBEDDING_PROVIDER", "test_double")
    monkeypatch.setattr(kbsvc, "SEM_MIN", 0.1)  # the double's sparse vectors have low cosines; real thresholds are tuned per model


def test_without_a_provider_search_is_keyword_only_and_says_so(client):
    o = signup(client)
    up(o, "a.txt", b"The furnace is located in the basement behind the red door of the building.")
    out = ask(o, "heater location")
    assert out["results"] == [] and out["mode"] == "keyword" and out["embedding_label"] == "not configured"


def test_meaning_search_finds_what_keywords_miss_and_labels_the_test_double(client, double):
    o = signup(client)
    up(o, "a.txt", b"The furnace is located in the basement behind the red door of the building.")
    out = ask(o, "heater location")
    assert out["results"] and out["results"][0]["found_by"] == "meaning" and out["results"][0]["meaning_similarity"] >= 0.1
    assert out["mode"] == "keyword + meaning" and out["embedding_label"] == "test double (not semantic)"
    kw = ask(o, "furnace basement")["results"][0]
    assert kw["found_by"] in ("keyword", "keyword + meaning")


def test_provider_failure_falls_back_to_keywords(client, double, monkeypatch):
    o = signup(client)
    up(o, "a.txt", b"The furnace is located in the basement behind the red door of the building.")
    def boom(texts): raise embeddings.EmbeddingError("timeout", "The embedding provider timed out.")
    monkeypatch.setattr(embeddings, "embed", boom)
    out = ask(o, "furnace basement")
    assert out["results"] and out["mode"] == "keyword" and "failed (timeout)" in out["note"]


def test_documents_added_before_a_provider_existed_can_be_reindexed(client, monkeypatch):
    monkeypatch.setattr(kbsvc, "SEM_MIN", 0.1)
    o = signup(client)
    up(o, "a.txt", b"The furnace is located in the basement behind the red door of the building.")
    monkeypatch.setattr(config, "EMBEDDING_PROVIDER", "test_double")
    assert ask(o, "heater")["results"] == [] and "No passages have embeddings" in ask(o, "heater")["note"]
    assert o.post("/api/knowledge/reindex").json()["embedded"] == 1
    assert ask(o, "heater")["results"][0]["found_by"] == "meaning"


def test_reindex_without_provider_is_a_clear_error(client):
    r = signup(client).post("/api/knowledge/reindex")
    assert r.status_code == 409 and r.json()["code"] == "not_configured"


def test_semantic_retrieval_never_crosses_organizations_or_properties(client, double):
    o = signup(client)
    ids = world(o)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    up(o, "elm.txt", b"Elm Court furnace room is locked and the key is held by the superintendent.", property_id=str(p2["id"]))
    up(o, "oak.txt", b"Oak Plaza furnace room is open to staff during daytime working hours only.", property_id=str(ids["property"]))
    pm = add_member(o, "property_manager", property_ids=[ids["property"]])
    texts = " ".join(r["text"] for r in ask(pm, "heater room")["results"])
    assert "Oak Plaza" in texts and "Elm Court" not in texts
    assert "Elm Court" in " ".join(r["text"] for r in ask(o, "heater room")["results"])
    b = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert ask(b, "heater room")["results"] == []
    assert pm.post("/api/knowledge/reindex").status_code == 403

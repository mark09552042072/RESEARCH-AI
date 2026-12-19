"""Deterministic checks for model verdicts and verbatim abstract quotations."""

ALLOWED_VERDICTS = {"SUPPORTED", "REFUTED", "MIXED", "INSUFFICIENT_EVIDENCE"}
ALLOWED_RELATIONS = {"supports", "contradicts", "context"}
ALLOWED_INTENTS = {"answer", "summary", "citation", "extract", "other"}


def verify_evidence(result, sources):
    if not isinstance(result, dict):
        raise ValueError("The provider response was not a JSON object.")

    verdict = str(result.get("verdict") or "").strip().upper()
    if verdict not in ALLOWED_VERDICTS:
        raise ValueError("The provider returned an unsupported verdict.")

    by_id = {source["id"]: source for source in sources}
    verified = []
    rejected = 0
    evidence = result.get("evidence")
    for item in evidence[:12] if isinstance(evidence, list) else []:
        if not isinstance(item, dict):
            rejected += 1
            continue
        source = by_id.get(str(item.get("source_id") or ""))
        quote = item.get("quote")
        relation = str(item.get("relation") or "").strip().lower()
        if (
            source is None
            or not isinstance(quote, str)
            or not quote
            or len(quote) > 500
            or quote not in source["text"]
            or relation not in ALLOWED_RELATIONS
        ):
            rejected += 1
            continue
        verified.append({
            "source_id": source["id"],
            "quote": quote,
            "relation": relation,
            "citation": source["citation"],
            "url": source["url"],
            "title": source["title"],
        })

    relations = {item["relation"] for item in verified}
    if verdict == "SUPPORTED":
        if "contradicts" in relations and "supports" in relations:
            verdict = "MIXED"
        elif "supports" not in relations:
            verdict = "INSUFFICIENT_EVIDENCE"
    elif verdict == "REFUTED":
        if "supports" in relations and "contradicts" in relations:
            verdict = "MIXED"
        elif "contradicts" not in relations:
            verdict = "INSUFFICIENT_EVIDENCE"
    elif verdict == "MIXED" and not {"supports", "contradicts"}.issubset(relations):
        verdict = "INSUFFICIENT_EVIDENCE"

    warnings = []
    if rejected:
        warnings.append(f"{rejected} unsupported or non-verbatim quote(s) were omitted.")
    if verdict == "INSUFFICIENT_EVIDENCE":
        warnings.append("The retrieved abstracts do not support a reliable verdict.")
    return {"verdict": verdict, "evidence": verified, "warnings": warnings}


def verify_final_stage(original, proposed, sources):
    if not isinstance(proposed, dict) or proposed.get("verdict") != original["verdict"]:
        raise ValueError("The final provider changed the verdict.")
    rows = {
        (item["source_id"], item["quote"], item["relation"])
        for item in original["evidence"]
    }
    proposed_evidence = proposed.get("evidence")
    if not isinstance(proposed_evidence, list):
        raise ValueError("The final provider changed the evidence structure.")
    proposed_rows = []
    for item in proposed_evidence:
        if not isinstance(item, dict):
            raise ValueError("The final provider returned malformed evidence.")
        row = (item.get("source_id"), item.get("quote"), item.get("relation"))
        if row not in rows:
            raise ValueError("The final provider changed or added evidence.")
        proposed_rows.append(row)
    if set(proposed_rows) != rows or len(proposed_rows) != len(rows):
        raise ValueError("The final provider removed or duplicated evidence.")
    return verify_evidence(proposed, sources)


def verify_chat(result, sources):
    """Keep chat text bounded and attach only source-verified quotations."""
    if not isinstance(result, dict):
        raise ValueError("The provider response was not a JSON object.")
    intent = str(result.get("intent") or "other").strip().lower()
    if intent not in ALLOWED_INTENTS:
        intent = "other"
    answer = result.get("answer", "")
    if not isinstance(answer, str) or len(answer) > 5000:
        raise ValueError("The provider returned an invalid answer.")

    evidence_result = verify_evidence({
        "verdict": "INSUFFICIENT_EVIDENCE",
        "evidence": result.get("evidence", []),
    }, sources)
    evidence = evidence_result["evidence"]
    warnings = evidence_result["warnings"]
    if not evidence and intent != "citation":
        answer = "I couldn't verify a relevant quotation in the available source text, so I can't give a source-grounded answer."
        warnings.append("No exact supporting quotation could be verified.")
    return {
        "intent": intent,
        "answer": answer.strip(),
        "evidence": evidence,
        "warnings": list(dict.fromkeys(warnings)),
    }

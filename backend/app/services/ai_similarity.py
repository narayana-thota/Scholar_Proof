"""Similarity checking against all other students' submissions."""
import hashlib
import math
import re
import uuid
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import (
    AuditLog, Case, CaseEvent, EvidenceItem, CaseEvidence, IntegrityRule,
    Learner, ReportMatch, SimilarityReport, Submission, User,
)

STOP = set("the a an and or of to in is are was were be been for on with as by at from this that it its".split())
WORD = re.compile(r"[a-z0-9]+")


def tokens(text: str):
    return [w for w in WORD.findall((text or "").lower()) if w not in STOP and len(w) > 1]


def ngrams(words, n):
    return [" ".join(words[i:i + n]) for i in range(max(0, len(words) - n + 1))]


def cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b.get(k, 0) for k in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def tfidf_vectors(docs):
    doc_terms = []
    df = Counter()
    for words in docs:
        terms = words + ngrams(words, 2)
        counts = Counter(terms)
        doc_terms.append(counts)
        for term in counts:
            df[term] += 1
    n = len(docs)
    vectors = []
    for counts in doc_terms:
        vec = Counter()
        for term, count in counts.items():
            idf = math.log((1 + n) / (1 + df[term])) + 1.0
            vec[term] = (1 + math.log(count)) * idf
        vectors.append(vec)
    return vectors


def char_vector(text: str) -> Counter:
    clean = re.sub(r"\s+", " ", (text or "").lower())
    return Counter(clean[i:i + 3] for i in range(max(0, len(clean) - 2)))


def shingles(words, n=5):
    if len(words) < n:
        return {" ".join(words)} if words else set()
    return set(ngrams(words, n))


def sentences(text: str):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [p.strip() for p in parts if len(p.strip()) >= 25][:60]


def matched_sentences(new_text: str, other_text: str, limit=3):
    pairs = []
    other = sentences(other_text)
    other_sets = [set(tokens(s)) for s in other]
    for sent in sentences(new_text):
        words = set(tokens(sent))
        if not words:
            continue
        best, best_score = None, 0.0
        for cand, cand_words in zip(other, other_sets):
            if not cand_words:
                continue
            score = len(words & cand_words) / len(words | cand_words)
            if score > best_score:
                best, best_score = cand, score
        if best and best_score >= 0.35:
            pairs.append({
                "your_sentence": sent[:300],
                "matched_sentence": best[:300],
                "overlap_percent": round(best_score * 100, 1),
            })
    pairs.sort(key=lambda p: -p["overlap_percent"])
    return pairs[:limit]


def category_for(score: float):
    if score >= 75:
        return "CRITICAL", "REVIEW", "CRITICAL"
    if score >= 55:
        return "HIGH", "REVIEW", "HIGH"
    if score >= 40:
        return "MODERATE", "REVIEW", "MEDIUM"
    if score >= 20:
        return "MODERATE", "MONITOR", "LOW"
    return "LOW", "NO_FLAG", "LOW"


def analyze_against_all_users(db: Session, content_text: str,
                              owner_user_id=None, exclude_submission_id=None):
    """Compare against every other student's submission stored in the DB."""
    query = db.query(Submission).filter(
        Submission.content_text.isnot(None), Submission.content_text != ""
    )
    if exclude_submission_id:
        query = query.filter(Submission.submission_id != exclude_submission_id)
    others = []
    for sub in query.all():
        if owner_user_id is not None and sub.owner_user_id == owner_user_id:
            continue
        others.append(sub)

    if not others:
        return {"overall_score": 0.0, "category": "LOW", "action": "NO_FLAG",
                "checked_against": 0, "matches": []}

    new_words = tokens(content_text)
    docs = [new_words] + [tokens(s.content_text) for s in others]
    vectors = tfidf_vectors(docs)
    new_char = char_vector(content_text)
    new_shingles = shingles(new_words)

    matches = []
    for idx, sub in enumerate(others, start=1):
        tfidf = cosine(vectors[0], vectors[idx])
        char = cosine(new_char, char_vector(sub.content_text))
        other_shingles = shingles(docs[idx])
        jaccard = (len(new_shingles & other_shingles) /
                   len(new_shingles | other_shingles)) if (new_shingles | other_shingles) else 0.0
        score = round((0.55 * tfidf + 0.25 * char + 0.20 * jaccard) * 100, 2)
        if score < 5:
            continue
        learner = db.query(Learner).filter(Learner.learner_id == sub.learner_id).first()
        owner = (db.query(User).filter(User.user_id == sub.owner_user_id).first()
                 if sub.owner_user_id else None)
        matches.append({
            "matched_submission_id": sub.submission_id,
            "matched_title": sub.title or sub.content_reference,
            "matched_user_id": sub.owner_user_id,
            "matched_learner_name": (owner.full_name if owner else
                                     learner.full_name if learner else "Unknown learner"),
            "matched_learner_email": (owner.email if owner else
                                      learner.email if learner else None),
            "assessment_id": sub.assessment_id,
            "similarity_percent": score,
            "matched_sentences": matched_sentences(content_text, sub.content_text),
        })

    matches.sort(key=lambda m: -m["similarity_percent"])
    overall = matches[0]["similarity_percent"] if matches else 0.0
    category, action, _priority = category_for(overall)
    return {
        "overall_score": overall,
        "category": category,
        "action": action,
        "checked_against": len(others),
        "matches": matches[:10],
    }


def ensure_rule(db: Session) -> IntegrityRule:
    rule = db.query(IntegrityRule).filter(IntegrityRule.rule_id == "RULE-AI-40").first()
    if not rule:
        rule = IntegrityRule(
            rule_id="RULE-AI-40", rule_name="Similarity review threshold",
            description="Similarity >= 40% against any other student needs review.",
            minimum_score=40, maximum_score=100, action="REVIEW",
        )
        db.add(rule)
        db.flush()
    return rule


def persist_analysis(db: Session, submission: Submission, result: dict, actor: str):
    """Save report + matches; auto-create case + evidence when flagged."""
    rule = ensure_rule(db)
    report_id = f"REP-{uuid.uuid4().hex[:12].upper()}"
    category, action, priority = category_for(result["overall_score"])
    report = SimilarityReport(
        report_id=report_id, submission_id=submission.submission_id,
        evaluated_rule_id=rule.rule_id, similarity_score=result["overall_score"],
        matched_source_count=len(result["matches"]), report_category=category,
        review_action=action, generated_at=datetime.utcnow(),
        generator_version="similarity-check",
        llm_verdict=(str(result.get("llm_analysis")) if result.get("llm_analysis") else None),
    )
    db.add(report)
    db.flush()
    for i, match in enumerate(result["matches"], start=1):
        db.add(ReportMatch(
            report_id=report_id, match_sequence=i,
            source_reference=f"submission:{match['matched_submission_id']}",
            match_percentage=match["similarity_percent"], match_type="TEXT_MATCH",
            description=f"Matched {match['matched_learner_name']}",
            matched_submission_id=match["matched_submission_id"],
            matched_user_id=match["matched_user_id"],
            matched_learner_name=match["matched_learner_name"],
        ))

    case_id = None
    if result["overall_score"] >= 40:
        case_id = f"CASE-{uuid.uuid4().hex[:8].upper()}"
        db.add(Case(
            case_id=case_id, submission_id=submission.submission_id,
            report_id=report_id, rule_id=rule.rule_id, case_status="OPEN",
            priority=priority, due_at=datetime.utcnow() + timedelta(days=7),
        ))
        db.flush()
        evidence_id = f"EV-{uuid.uuid4().hex[:10].upper()}"
        top = result["matches"][0] if result["matches"] else {}
        db.add(EvidenceItem(
            evidence_id=evidence_id, evidence_type="TEXT_MATCH",
            evidence_reference=f"report:{report_id}",
            description=(f"Similarity {result['overall_score']}% against "
                         f"{top.get('matched_learner_name', 'another student')} "
                         f"({top.get('matched_submission_id', '-')})."),
            content_hash=hashlib.sha256((submission.content_text or "").encode()).hexdigest(),
            added_by="Similarity checking",
        ))
        db.flush()
        db.add(CaseEvidence(case_id=case_id, evidence_id=evidence_id))
        db.add(CaseEvent(
            case_id=case_id, event_type="CASE_CREATED",
            event_description=f"Auto-created: similarity {result['overall_score']}% "
                              f"checked against {result['checked_against']} other submissions.",
            actor_reference=actor, event_data={"report_id": report_id},
        ))
    db.add(AuditLog(
        case_id=case_id, actor_type="USER", actor_reference=actor,
        entity_type="SIMILARITY_REPORT", entity_reference=report_id,
        action="SIMILARITY_CHECK",
        event_data={"score": result["overall_score"],
                    "checked_against": result["checked_against"]},
    ))
    submission.status = "ANALYZED"
    db.commit()
    return report_id, case_id


def compare_two_texts(text_a: str, text_b: str):
    words_a, words_b = tokens(text_a), tokens(text_b)
    vectors = tfidf_vectors([words_a, words_b])
    tfidf = cosine(vectors[0], vectors[1])
    char = cosine(char_vector(text_a), char_vector(text_b))
    sh_a, sh_b = shingles(words_a), shingles(words_b)
    jaccard = len(sh_a & sh_b) / len(sh_a | sh_b) if (sh_a | sh_b) else 0.0
    score = round((0.55 * tfidf + 0.25 * char + 0.20 * jaccard) * 100, 2)
    category, action, _ = category_for(score)
    return {
        "overall_score": score, "category": category, "action": action,
        "matched_sentences": matched_sentences(text_a, text_b, limit=5),
    }
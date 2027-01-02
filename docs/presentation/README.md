# Phase 12 — Presentation and demonstration (draft)

References #34. Audience, duration, phase numbering and final visual
approval remain pending. Proposed 7–8 minute Azerbaijani team presentation.
Open `docs/presentation/index.html` locally in a browser; no network,
credentials, screenshots of real inboxes, or external assets are required.
Keyboard arrows and print/PDF are supported. The deck is a reviewable
visual draft, not final acceptance evidence.

## Speaker notes (suggested, not assigned)

1. **Intro (35s):** Tədbir dəvətləri çoxaldıqda hər cavabı əl ilə idarə
   etmək çətinləşir. Agent bu məlumatları strukturlaşdırır.
2. **Problem (45s):** Fərqli dillər, çatışmayan nümayəndə məlumatları,
   sonrakı düzəlişlər və dublikatlar.
3. **Solution (45s):** AI təklif verir, backend yoxlayır, nəticə
   izlənə bilən formada saxlanılır. Şübhəli hallarda insan qərar verir.
4. **Architecture (55s):** Adapter, analyzer, pipeline, SQLite, FastAPI,
   Streamlit və Sheets sərhədlərini izah edin. Gmail yalnız read-only.
5. **Business rules (40s):** Təsdiq edilmiş iştirakla məlumat tamlığının
   fərqini demo-002 və demo-005 üzərindən göstərin.
6. **Dataset (35s):** 7 təşkilat, 10 məktub, 3 dil; 9 analiz, 1 dublikat.
7. **Demo (100s):** Dashboard, təşkilat cavabı, versiya tarixçəsi, review
   və dublikat. Aşağıdakı hazır branch yoxlama addımlarına əməl edin.
8. **QA evidence (45s):** Ayrı Phase 8/9 CI nəticələri; live OpenAI və Gmail
   yoxlaması hələ tələb olunur.
9. **Security (45s):** Read-only Gmail, local API, secret redaction və
   təsdiqlənməmiş uzaqdan deployment sərhədi.
10. **Close (35s):** Növbəti məqsəd canlı sınaqlar və rəsmi qəbul.
    Məlumatların izlənə bilən idarəçiliyi layihənin əsas dəyəridir.

Suggested role split: project lead opens/closes; backend explains workflow;
integration explains Gmail/Sheets; frontend demonstrates UI; QA explains
test evidence. No person is assigned without team approval.

## Controlled demonstration checklist

- Use an isolated checkout and disposable DATABASE_PATH, Python 3.13.
- Install pinned requirements; run `python -m pytest -q` with live disabled.
- Run `python -m app.bootstrap`, start API on 127.0.0.1:8000 and Streamlit
  on 127.0.0.1:8501. Show organization list and existing demo metadata.
- Without OpenAI credentials do not claim successful analysis. Show offline
  test evidence instead. For a live run use approved model and synthetic
  inputs only; run Phase 8 evaluator after acceptance.
- With accepted Phase 7, verify manual approve/correction, history and review
  queue before showing. Capture screenshots from the actual app using
  synthetic data only; do not fabricate UI or expose private addresses.
- With accepted Phase 9, use only approved test mailbox/label and
  read-only consent, preview first. Do not show real inbox contents.
- Record exact commit, CI run, demo outcome and known issues before presenting.

## Evidence references

- Phase 6: main docs/PROJECT_STATUS.md, PR #60, seven real Sheets rows.
- Phase 7: PR #63 (open at time of preparation).
- Phase 8: PR #65, CI run 47510123089, 873 passed/9 skipped.
- Phase 9: PR #66, CI run 47511422123, 873 passed/9 skipped.
- Phase 10/11: proposals; verify new results before updating slides.
- The two 873 counts are independent snapshots, not cumulative.
- Verify current status and replace this dated evidence immediately before
  final presentation. Do not present unmerged features as accepted.

## Q&A preparation

**Why separate status and review?** Participation decision is independent
of missing details. A confirmed organization may still need review.

**How do you avoid duplicates?** Provider message identity and content
fingerprint, plus transactional versioning; no semantic duplicate claims.

**What happens when AI is wrong?** Backend validation rejects unsafe
proposals; ambiguous cases are routed to review. Real accuracy is measured
separately; fixture replay does not prove model performance.

**Can Gmail send emails?** No. Read-only integration scope excludes send,
auto-reply and attachment access.

**Is the project production-ready?** Not yet: real AI/Gmail verification,
approved security boundary, integrated tests and formal acceptance remain.

## Final presentation gate

Project Lead approves audience, duration and roles; refresh the deck's
evidence; add actual synthetic screenshots; rehearse the approved demo;
verify no secrets or personal data; obtain formal sign-off. Browser deck
is a reusable starting artifact, not proof of rehearsal or final acceptance.

"""Scout: Streamlit app. Three human checkpoints; Scout never contacts anyone."""
from __future__ import annotations

import io
import json
import os
import re
import time
import traceback
import zipfile
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
KEY_NAMES = ["GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "TAVILY_API_KEY"]
REJECT_REASONS = ["", "too_big", "too_small", "wrong_country", "competitor", "not_relevant", "already_customer"]
STEPS = ["Describe", "Checkpoint A", "Searching", "Checkpoint B", "Briefs", "Checkpoint C"]

st.set_page_config(page_title="Scout: find who should buy", page_icon="🧭", layout="wide")

# Streamlit Cloud secrets -> env (never written to disk)
try:
    for _k in KEY_NAMES:
        if _k in st.secrets and not os.getenv(_k):
            os.environ[_k] = str(st.secrets[_k])
except Exception:
    pass


def init_state() -> None:
    defaults = {"step": 0, "run": None, "log": [], "form": {}, "error": None,
                "offline": False, "replay": None, "started_at": None}
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def apply_env() -> None:
    """Per-visitor settings go into a per-run overlay, never os.environ (shared by every visitor)."""
    from scout.runenv import set_overlay
    values = {"SCOUT_PROVIDER_OVERRIDE": "mock" if st.session_state.offline else "",
              "SCOUT_OFFLINE": "1" if st.session_state.offline else ""}
    for k in KEY_NAMES:
        v = (st.session_state.get(f"byok_{k}") or "").strip()
        if v:
            values[k] = v
    set_overlay(values)


@st.cache_resource
def _usage() -> dict:
    return {"window_start": time.time(), "runs": 0}


LIVE_RUNS_PER_SESSION = 3
LIVE_RUNS_PER_HOUR = 30


def allow_live_run() -> bool:
    """Protect the shared free quotas: a few live runs per visitor and per hour. Offline demo is unlimited."""
    if st.session_state.offline:
        return True
    usage = _usage()
    if time.time() - usage["window_start"] > 3600:
        usage.update(window_start=time.time(), runs=0)
    if st.session_state.get("live_runs", 0) >= LIVE_RUNS_PER_SESSION or usage["runs"] >= LIVE_RUNS_PER_HOUR:
        st.warning("The shared free quota is busy. Add your own free key in the sidebar, use the Offline demo, or load a replay.")
        return False
    usage["runs"] += 1
    st.session_state.live_runs = st.session_state.get("live_runs", 0) + 1
    return True


_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)[^)]*\)")


def safe_md(text: str, allowed_urls: set[str] | None = None) -> str:
    """Web text and model output are untrusted: drop images (tracking pixels) and links not in the evidence."""
    text = _MD_IMAGE.sub("", text or "")
    allowed = allowed_urls or set()
    return _MD_LINK.sub(lambda m: m.group(0) if m.group(2) in allowed else f"{m.group(1)} ({m.group(2)})", text)


def safe_filename(name: str) -> str:
    return (re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "brief")[:60]


def show_error(stage: str, exc: Exception) -> None:
    name = type(exc).__name__
    hint = "Try again in a minute."
    if "Budget" in name:
        hint = "This run hit its free-tier budget. Start a new run, or narrow your segments."
    elif "key" in str(exc).lower() or "provider" in str(exc).lower() or "auth" in str(exc).lower():
        hint = "No free model answered. Add a free key in the sidebar (Groq or Gemini take 2 minutes), or switch on Offline demo."
    st.error(f"Scout could not finish **{stage}**. {hint}")
    with st.expander("Technical detail"):
        st.code("".join(traceback.format_exception(exc))[-3000:])


def trace_totals(run) -> dict:
    try:
        return run.ctx.trace.totals()
    except Exception:
        return {}


def budget_limits(run) -> dict:
    try:
        return run.ctx.settings["budgets"]
    except Exception:
        return {"max_llm_calls": 60, "max_pages": 25, "max_searches": 15}


def example_product() -> dict:
    for p in [ROOT / "evals/golden/sitesnap.json", ROOT / "tests/fixtures/golden/sitesnap.json"]:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {}


def get_run_class():
    from scout.orchestrator import Run
    return Run


def as_dict(obj):
    return obj.model_dump() if hasattr(obj, "model_dump") else obj


# ---------------------------------------------------------------- sidebar
def sidebar() -> None:
    with st.sidebar:
        st.markdown("## 🧭 Scout")
        st.caption("Find who should buy, and why. **You decide.**")
        for i, name in enumerate(STEPS):
            mark = "✅" if i < st.session_state.step else ("➡️" if i == st.session_state.step else "▫️")
            st.markdown(f"{mark} {i + 1}. {name}")
        run = st.session_state.run
        if run is not None:
            t, lim = trace_totals(run), budget_limits(run)
            st.markdown("**Free-tier budget used**")
            for label, used_key, max_key in [("AI calls", "llm_calls", "max_llm_calls"),
                                             ("Pages read", "pages", "max_pages"),
                                             ("Searches", "searches", "max_searches")]:
                used, mx = t.get(used_key, 0), lim.get(max_key, 1) or 1
                st.progress(min(used / mx, 1.0), text=f"{label}: {used}/{mx}")
        st.divider()
        st.toggle("Offline demo (mock models, no keys)", key="offline",
                  help="Runs the whole flow with built-in sample answers. Good for a first look.")
        with st.expander("Bring your own free key"):
            st.caption("All free tiers, no card needed. Keys stay in this browser session only.")
            for k in KEY_NAMES:
                st.text_input(k, type="password", key=f"byok_{k}")
        replay_dir = ROOT / "demo/replay"
        runs = sorted(p.name for p in replay_dir.iterdir() if p.is_dir()) if replay_dir.exists() else []
        if runs:
            choice = st.selectbox("Replay a saved demo run", ["—"] + runs)
            if choice != "—" and st.button("Load replay"):
                load_replay(replay_dir / choice)
        st.divider()
        if st.button("Start over"):
            for k in list(st.session_state.keys()):
                if k != "offline" and not k.startswith("byok_") and k != "live_runs":
                    del st.session_state[k]
            st.rerun()
        st.caption("0 paid AI calls. Runtime uses free tiers only.")


def load_replay(folder: Path) -> None:
    try:
        Run = get_run_class()
        run = Run.load(folder.name, runs_dir=folder.parent)
        st.session_state.run = run
        st.session_state.replay = folder.name
        status = getattr(run, "status", "checkpoint_b")
        st.session_state.step = {"checkpoint_a": 1, "checkpoint_b": 3, "checkpoint_c": 5, "done": 5}.get(status, 3)
        st.rerun()
    except Exception as exc:
        show_error("loading the replay", exc)


# ---------------------------------------------------------------- steps
def step_describe() -> None:
    st.title("What are you selling?")
    st.write("Paste your product. Scout will suggest who to target, find real companies that fit, "
             "and explain why. You approve every step.")
    form = st.session_state.form
    if st.button("Load example (SiteSnap, construction)"):
        ex = example_product()
        form.update(url=ex.get("product_url") or "", desc=ex.get("product_description", ""),
                    country=ex.get("target_country", ""),
                    size=(ex.get("constraints") or {}).get("company_size", ""),
                    never=", ".join((ex.get("constraints") or {}).get("never_suggest", [])))
        for k in ["url", "desc", "country", "size", "never"]:
            st.session_state[f"in_{k}"] = form[k]
    url = st.text_input("Product website (optional)", key="in_url")
    desc = st.text_area("Describe your product: what it does, who it's for, rough price",
                        key="in_desc", height=160)
    c1, c2 = st.columns(2)
    country = c1.text_input("Target country", key="in_country", placeholder="France")
    size = c2.text_input("Company size", key="in_size", placeholder="50-500 employees")
    never = st.text_input("Never suggest (competitors, existing clients), comma separated", key="in_never")
    if st.button("Analyse my product", type="primary", disabled=not (desc.strip() or url.strip())) and allow_live_run():
        constraints = {"target_country": country, "company_size": size,
                       "never_suggest": [x.strip() for x in never.split(",") if x.strip()]}
        with st.spinner("Reading your product and thinking about who buys it..."):
            try:
                run = get_run_class()()
                run.start(desc, url or None, constraints)
                st.session_state.run = run
                st.session_state.started_at = time.time()
                st.session_state.step = 1
                st.rerun()
            except Exception as exc:
                show_error("the product analysis", exc)


def step_checkpoint_a() -> None:
    run = st.session_state.run
    st.title("Checkpoint A: Is this right?")
    st.caption("Scout only knows what you told it and what it read. Correct it before it searches.")
    p = run.profile
    with st.container(border=True):
        st.subheader(p.name)
        one = st.text_input("One-liner", p.one_liner)
        problem = st.text_area("Problem it solves", p.problem, height=80)
        c1, c2, c3 = st.columns(3)
        targets = c1.text_area("Target customers", "\n".join(p.target_customers), height=90)
        price = c2.text_input("Price signal", p.price_signal)
        geo = c3.text_input("Geography", p.geography)
        if p.buyer_type in ("b2c", "unclear"):
            st.warning(f"Scout thinks this is **{p.buyer_type.upper()}**. Segments below target channel partners "
                       "and communities rather than companies as buyers.")
    wrong = []
    if p.assumptions:
        st.markdown("#### Assumptions I made: tick the wrong ones")
        for i, a in enumerate(p.assumptions):
            if st.checkbox(a, key=f"assume_{i}"):
                wrong.append(a)
    if p.clarifying_questions:
        st.info("**Questions for you:**\n\n" + "\n".join(f"- {q}" for q in p.clarifying_questions))

    st.markdown("### Who should we look at? Pick 1 to 3 segments")
    chosen = []
    cols = st.columns(min(3, max(1, len(run.segments))))
    for i, seg in enumerate(run.segments):
        with cols[i % len(cols)].container(border=True):
            st.markdown(f"**{seg.name}**")
            if seg.playbook:
                st.caption(f"📘 playbook: {seg.playbook}")
            st.write(seg.why)
            if seg.buyer_roles:
                st.markdown("**Who buys:** " + ", ".join(seg.buyer_roles))
            if seg.buying_signals:
                st.markdown("**Signals:** " + "; ".join(seg.buying_signals[:4]))
            if seg.red_flags:
                st.markdown("**Red flags:** " + "; ".join(seg.red_flags[:3]))
            for q in seg.challenge_questions:
                st.warning(f"🤔 Think about this: {q}")
            if st.checkbox("Search this segment", key=f"seg_{seg.id}"):
                chosen.append(seg.id)
    custom = st.text_input("Or add your own segment (optional)", placeholder="e.g. Facility managers of hospitals in Lyon")
    n = len(chosen) + (1 if custom.strip() else 0)
    if n > 3:
        st.error("Pick at most 3 segments, so the search stays focused and inside the free budget.")
    edited = p.model_copy(update={
        "one_liner": one, "problem": problem, "price_signal": price, "geography": geo,
        "target_customers": [t.strip() for t in targets.splitlines() if t.strip()],
        "assumptions": [a for a in p.assumptions if a not in wrong],
        "constraints": list(p.constraints) + [f"Founder says this is wrong: {a}" for a in wrong],
    })
    changed = run.material_changes(edited) if hasattr(run, "material_changes") and not st.session_state.replay else []
    if changed:
        st.info("You corrected: " + ", ".join(c.replace("_", " ") for c in changed)
                + ". The segments above were proposed before your corrections.")
        if st.button("Update segments from my corrections"):
            with st.spinner("Re-thinking the segments with your corrections..."):
                try:
                    run.revise_segments(edited)
                    for k in [k for k in st.session_state if str(k).startswith(("seg_", "assume_"))]:
                        del st.session_state[k]
                    st.rerun()
                except Exception as exc:
                    show_error("updating the segments", exc)
    if st.button("Search for prospects", type="primary", disabled=not (1 <= n <= 3)):
        st.session_state.step = 2
        st.session_state.pending_a = (edited, chosen, [custom.strip()] if custom.strip() else [])
        st.rerun()


def step_searching() -> None:
    run = st.session_state.run
    st.title("Scout is searching")
    st.caption("Every company is checked against its own website. Anything Scout can't verify is dropped, with the reason shown.")
    edited, chosen, custom = st.session_state.pending_a
    with st.status("Searching the public web...", expanded=True) as status:
        def log(msg: str) -> None:
            st.session_state.log.append(msg)
            status.write(msg)
        try:
            try:
                run.ctx.log = log
            except Exception:
                pass
            run.submit_checkpoint_a(edited, chosen, custom)
            status.update(label="Done. Your shortlist is ready.", state="complete")
            st.session_state.step = 3
            time.sleep(0.4)
            st.rerun()
        except Exception as exc:
            status.update(label="Search stopped", state="error")
            st.session_state.search_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            show_error("the prospect search", exc)


def _assessment_map(run) -> dict:
    return {a.candidate_id: a for a in (run.assessments or [])}


def step_checkpoint_b() -> None:
    run = st.session_state.run
    st.title("Checkpoint B: Who is worth your time?")
    st.caption("Approve the ones you'd really call. Reject with a reason and Scout re-ranks the rest. Open **Why?** to check the evidence yourself.")
    amap = _assessment_map(run)
    seg_names = {s.id: s.name for s in run.segments}
    kept = [c for c in run.candidates if c.status == "kept"]
    kept.sort(key=lambda c: -(amap[c.id].total if c.id in amap else 0))
    if not kept:
        st.warning("Scout found no company it could verify. Try a broader segment or another country.")
    rows = []
    for c in kept:
        a = amap.get(c.id)
        rows.append({"approve": False, "company": c.name, "segment": seg_names.get(c.segment_id, c.segment_id),
                     "fit": round(a.total) if a else 0, "confidence": a.confidence if a else "low",
                     "website": c.website, "reject_reason": "", "id": c.id})
    edited = st.data_editor(
        rows, key="cb_table", hide_index=True, width="stretch", disabled=["company", "segment", "fit", "confidence", "website", "id"],
        column_config={
            "approve": st.column_config.CheckboxColumn("Approve"),
            "fit": st.column_config.ProgressColumn("Fit", min_value=0, max_value=100, format="%d"),
            "website": st.column_config.LinkColumn("Website"),
            "reject_reason": st.column_config.SelectboxColumn("Reject because", options=REJECT_REASONS),
            "id": None,
        })
    if hasattr(run, "judge_independence"):
        ji = run.judge_independence()
        if ji["judge_models"]:
            if ji["independent"]:
                st.caption("Independent check: scores came from " + ", ".join(ji["judge_models"])
                           + ", a different model family from the research models (" + ", ".join(ji["research_models"]) + ").")
            else:
                st.warning("Heads-up: on this run the judge fell back to the same model family as the research step ("
                           + ", ".join(ji["judge_models"]) + "), so the scoring is not fully independent.")
    st.markdown("### Why? Check the reasoning")
    for c in kept:
        a = amap.get(c.id)
        if not a:
            continue
        with st.expander(f"{c.name}: {round(a.total)}/100 ({a.confidence} confidence)"):
            ev = {e.source_id: e for e in c.evidence}
            for s in a.scores:
                st.markdown(f"**{s.criterion.replace('_', ' ').title()}**: {s.score:g}/{s.max:g}")
                st.progress(min(s.score / s.max, 1.0) if s.max else 0.0)
                refs = " ".join(f"[{i}]({ev[i].url})" for i in s.evidence_ids if i in ev)
                st.caption(f"{s.reasoning} {refs}")
            st.warning(f"😈 Devil's advocate: {a.devils_advocate}")
            for u in a.unsupported_claims:
                st.markdown(f":red[Unsupported claim removed from the score: {u}]")
            if c.evidence:
                st.markdown("**Sources**")
                for e in c.evidence:
                    st.markdown(f"- [{e.source_id}] [{safe_md(e.title or e.url)}]({e.url}): “{safe_md(e.snippet[:220])}”")
            if getattr(c, "verification", None):
                st.caption("Checks: " + " · ".join(c.verification))
    dropped = [c for c in run.candidates if c.status == "dropped"]
    if dropped:
        with st.expander(f"Dropped candidates and why ({len(dropped)})"):
            for c in dropped:
                st.markdown(f"- **{c.name}** ({c.domain}): {c.drop_reason}")

    decisions = {}
    for r in edited:
        if r["approve"] or r["reject_reason"]:
            decisions[r["id"]] = {"approve": bool(r["approve"]) and not r["reject_reason"],
                                  "reason": r["reject_reason"] or None}
    approved = [k for k, v in decisions.items() if v["approve"]]
    c1, c2 = st.columns(2)
    if c1.button("Re-rank with my rejections", disabled=not any(v["reason"] for v in decisions.values())):
        try:
            if hasattr(run, "rerank"):
                run.rerank({k: v for k, v in decisions.items() if v["reason"]})
            st.session_state.pop("cb_table", None)
            st.rerun()
        except Exception as exc:
            show_error("re-ranking", exc)
    if c2.button(f"Write briefs for {len(approved)} approved", type="primary", disabled=not approved):
        with st.spinner("Writing one brief per approved company..."):
            try:
                run.submit_checkpoint_b(decisions)
                st.session_state.step = 5
                st.rerun()
            except Exception as exc:
                show_error("writing the briefs", exc)


def _brief_markdown(b) -> str:
    try:
        from scout.agents.writer import render_markdown
        return render_markdown(b)
    except Exception:
        return json.dumps(as_dict(b), indent=2)


def step_checkpoint_c() -> None:
    run = st.session_state.run
    st.title("Checkpoint C: Your briefs, your words")
    st.info("Scout never contacts anyone. Edit each brief, then decide yourself what to send and to whom.")
    briefs = run.briefs or []
    if not briefs:
        st.warning("No briefs yet. Go back and approve at least one company.")
        return
    texts = {}
    tabs = st.tabs([b.company for b in briefs])
    for tab, b in zip(tabs, briefs):
        with tab:
            key = f"brief_{b.candidate_id}"
            st.session_state.setdefault(key, _brief_markdown(b))
            c1, c2 = st.columns(2)
            texts[b.candidate_id] = c1.text_area("Edit", key=key, height=520, label_visibility="collapsed")
            with c2.container(border=True, height=520):
                st.markdown(safe_md(texts[b.candidate_id], {e.url for e in b.sources}))
            d1, d2 = st.columns(2)
            d1.download_button("Download this brief (.md)", texts[b.candidate_id],
                               file_name=f"{safe_filename(b.company)}.md", key=f"dl_{b.candidate_id}")
            try:
                from scout.export.pdf import brief_to_pdf
                d2.download_button("Download as one-page PDF", brief_to_pdf(texts[b.candidate_id]),
                                   file_name=f"{safe_filename(b.company)}.pdf", mime="application/pdf",
                                   key=f"pdf_{b.candidate_id}")
            except Exception as exc:  # export must never break the review screen
                d2.caption(f"PDF export unavailable: {exc}")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for b in briefs:
            z.writestr(f"{safe_filename(b.company)}_{b.candidate_id[:6]}.md", texts[b.candidate_id])
    z1, z2 = st.columns(2)
    z1.download_button("Download all briefs (.zip)", buf.getvalue(), file_name="scout_briefs.zip")
    try:
        from scout.export.pitch import render_deck_html
        if run.profile is not None:
            z2.download_button("Download pitch deck (.html)", render_deck_html(briefs, run.profile),
                               file_name="scout_pitch_deck.html", mime="text/html")
    except Exception as exc:
        z2.caption(f"Pitch deck unavailable: {exc}")
    if st.session_state.replay:
        st.caption("Replay mode: this is a saved run, nothing new was called.")
        return
    if st.button("Finish", type="primary"):
        try:
            run.finalize(texts)
            t = trace_totals(run)
            mins = (time.time() - (st.session_state.started_at or time.time())) / 60
            providers = sorted({c.provider for c in run.ctx.trace.calls if c.ok}) if hasattr(run, "ctx") else []
            st.success(f"Saved to `{getattr(run, 'folder', 'runs/')}`.")
            m = st.columns(4)
            m[0].metric("Your time on this run", f"{mins:.0f} min")
            m[1].metric("AI calls", t.get("llm_calls", 0))
            m[2].metric("Tokens", f"{t.get('tokens_in', 0) + t.get('tokens_out', 0):,}")
            m[3].metric("Paid calls", 0)
            if providers:
                st.caption("Free providers used: " + ", ".join(providers))
        except Exception as exc:
            show_error("saving", exc)


def run_trace_panel() -> None:
    run = st.session_state.run
    if run is None or not hasattr(run, "ctx"):
        return
    with st.expander("Run trace (every AI call, for transparency)"):
        calls = [as_dict(c) for c in run.ctx.trace.calls]
        if calls:
            st.dataframe(calls, width="stretch", hide_index=True)
        st.json(trace_totals(run))


def main() -> None:
    init_state()
    sidebar()
    apply_env()
    step = st.session_state.step
    if step > 0 and st.session_state.run is None:
        st.session_state.step = step = 0
    [step_describe, step_checkpoint_a, step_searching, step_checkpoint_b, step_checkpoint_c, step_checkpoint_c][step]()
    run_trace_panel()


main()

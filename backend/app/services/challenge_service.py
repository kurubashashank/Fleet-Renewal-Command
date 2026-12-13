"""Deterministic challenge service, evidence explorer, timeline, and official checker runner."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.answer import GROUPS, answer, explain_question, prepare
from engine.indexes import RenewalContext
from engine.loader import REQUIRED_TABLES, load_questions, load_tables
from engine.timeutils import format_ist, format_ist_12h, parse_ts
from ..config import settings
from ..core.exceptions import AppError
from ..core.validators import resolve_safe_dataset_dir, resolve_safe_output_path, validate_scored_row


class ChallengeService:
    """Manages cached dataset contexts, background runs, official checker, evidence, and timelines."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._contexts: Dict[str, RenewalContext] = {}
        self._questions: Dict[str, List[Dict[str, Any]]] = {}
        self._question_summaries: Dict[str, List[Dict[str, Any]]] = {}
        self._runs: Dict[str, Dict[str, Any]] = {}
        self._active_output_locks: set[str] = set()

    def _ensure_loaded(self, dataset_id: str) -> tuple[RenewalContext, List[Dict[str, Any]]]:
        folder = resolve_safe_dataset_dir(settings.data_root, dataset_id)
        with self._lock:
            if dataset_id not in self._contexts:
                tables = load_tables(folder)
                ctx = prepare(tables)
                qs = load_questions(folder)
                self._contexts[dataset_id] = ctx
                self._questions[dataset_id] = qs
                self._question_summaries[dataset_id] = self._build_question_summaries(ctx, qs)
            return self._contexts[dataset_id], self._questions[dataset_id]

    def prewarm_all(self) -> List[str]:
        """Preload all discovered datasets into memory so Rollout queries stay fast."""
        loaded = []
        for dataset_id in self._discover_dataset_ids():
            self._ensure_loaded(dataset_id)
            loaded.append(dataset_id)
        return loaded

    def _build_question_summaries(self, ctx: RenewalContext, qs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for q in qs:
            res = answer(q, ctx)
            action = res["next"]["action"] if res["next"] else "access_denied"
            viewer_staff = ctx.resolve_staff(q["org"], q["viewer"])
            viewer_name = viewer_staff["name"] if viewer_staff else q["viewer"]
            owner_id = res["followup"]["owner"] if res.get("followup") else None
            owner_name = self._staff_name(ctx, q["org"], owner_id) if owner_id else None
            lot = res["agreement"]["lot"] if res.get("agreement") else None
            ag_doc = ctx.docs_by_id.get(res["agreement"]["source"]) if res.get("agreement") else None
            ag_label = self._human_agreement_label(ag_doc["title"]) if ag_doc else None
            at_dt = parse_ts(q["at"])
            at_display = self._human_time(at_dt)
            rows.append({
                "id": q["id"],
                "org": q["org"],
                "viewer": q["viewer"],
                "viewer_name": viewer_name,
                "viewer_role": viewer_staff["role"] if viewer_staff else "unknown",
                "owner_name": owner_name,
                "lot": lot,
                "agreement_label": ag_label,
                "task": q["task"],
                "at": q["at"],
                "at_ist": format_ist(at_dt),
                "at_display": at_display,
                "text": q["text"],
                "category": action,
                "access_granted": res["agreement"] is not None,
                "scored": res,
            })
        return rows

    def _discover_dataset_ids(self) -> List[str]:
        if not settings.data_root.is_dir():
            return []
        ids = [
            p.name
            for p in settings.data_root.iterdir()
            if p.is_dir() and (p / "renewal" / "questions.jsonl").is_file()
        ]
        ids.sort(key=lambda s: (0, int(s)) if s.isdigit() else (1, s))
        return ids

    def list_datasets(self) -> List[Dict[str, Any]]:
        datasets = []
        for dataset_id in self._discover_dataset_ids():
            folder = resolve_safe_dataset_dir(settings.data_root, dataset_id)
            files = []
            for p in sorted(folder.glob("*.jsonl")):
                if p.name == "checks.jsonl":
                    continue
                files.append({"name": p.name, "size_bytes": p.stat().st_size})
            ctx, qs = self._ensure_loaded(dataset_id)
            staff_count = len(ctx.staff_by_id)
            label = f"Company Size {staff_count:,}"
            first_q = qs[0] if qs else None
            opening_q = min(qs, key=lambda q: (parse_ts(q["at"]), q["id"])) if qs else None
            task_counts: Dict[str, int] = {}
            for q in qs:
                task_counts[q["task"]] = task_counts.get(q["task"], 0) + 1
            multi_task = max(task_counts, key=lambda k: task_counts[k]) if task_counts else (first_q["task"] if first_q else None)
            multi_qs = [q for q in qs if q["task"] == multi_task] if multi_task else []
            granted_multi = [q for q in multi_qs if answer(q, ctx).get("agreement") is not None]
            pool = granted_multi or multi_qs or qs
            default_q = min(pool, key=lambda q: (parse_ts(q["at"]), q["id"])) if pool else opening_q
            default_task = ctx.tasks_by_id.get(multi_task) if multi_task else None
            default_detail = answer(default_q, ctx) if default_q else {}
            cutoff = (default_detail.get("agreement") or {}).get("cutoff")
            cutoff_display = self._human_time(parse_ts(cutoff)) if cutoff else None

            datasets.append({
                "id": dataset_id,
                "label": label,
                "path": str(folder),
                "question_count": len(qs),
                "task_count": len(ctx.tasks_by_id),
                "document_count": len(ctx.docs_by_id),
                "mail_count": len(ctx.raw_tables.get("mail", [])),
                "staff_count": staff_count,
                "default_question_id": default_q["id"] if default_q else None,
                "default_task_id": multi_task,
                "default_task_title": default_task["title"] if default_task else None,
                "default_cutoff": cutoff_display or cutoff,
                "evidence_kinds": [
                    {"id": name, "label": name.replace("_", " ").title()}
                    for name in ("documents", "mail", "signoffs", "handoffs", "chat", "policy", "reminders", "access")
                    if ctx.raw_tables.get(name)
                ],
                "files": files,
            })
        return datasets

    def list_tasks(self, dataset_id: str) -> List[Dict[str, Any]]:
        ctx, qs = self._ensure_loaded(dataset_id)
        q_counts: Dict[str, int] = {}
        for q in qs:
            q_counts[q["task"]] = q_counts.get(q["task"], 0) + 1
        items = []
        for task in ctx.tasks_by_id.values():
            base_doc = ctx.docs_by_id.get(task["source"])
            owner_name = self._staff_name(ctx, task["org"], task["owner"])
            items.append({
                "id": task["id"],
                "title": task["title"],
                "summary": task["summary"],
                "room": task["room"],
                "org": task["org"],
                "owner_name": owner_name,
                "agreement_title": self._human_agreement_label(base_doc["title"]) if base_doc else task["source"],
                "question_count": q_counts.get(task["id"], 0),
                "due": self._human_time(task["_due"]),
            })
        items.sort(key=lambda t: (-t["question_count"], t["title"], t["id"]))
        return items

    def _staff_label(self, ctx: RenewalContext, org: str, staff_id: Optional[str]) -> Optional[str]:
        if not staff_id:
            return None
        s = ctx.resolve_staff(org, staff_id)
        if s is None:
            return staff_id
        return f"{s['name']} ({s['role']})"

    def _staff_name(self, ctx: RenewalContext, org: str, staff_id: Optional[str]) -> Optional[str]:
        if not staff_id:
            return None
        s = ctx.resolve_staff(org, staff_id)
        return s["name"] if s is not None else staff_id

    @staticmethod
    def _human_time(dt: datetime) -> str:
        return format_ist_12h(dt)

    @staticmethod
    def _human_agreement_label(title: Optional[str]) -> Optional[str]:
        if not title:
            return None
        cleaned = title
        for suffix in (" SIGNED", " FINAL", " DRAFT"):
            if cleaned.endswith(suffix):
                cleaned = cleaned[: -len(suffix)]
        parts = [p.strip() for p in cleaned.split("/") if p.strip()]
        if len(parts) >= 3:
            shift = parts[2].replace(" renewal", "")
            return f"{parts[0]} · {parts[1]} ({shift})"
        return cleaned

    def _resolve_scored_metadata(
        self,
        ctx: RenewalContext,
        q: Dict[str, Any],
        scored: Dict[str, Any],
    ) -> Dict[str, Any]:
        org = q["org"]
        task = ctx.tasks_by_id.get(q["task"])
        viewer_staff = ctx.resolve_staff(org, q["viewer"])

        resolved: Dict[str, Any] = {
            "viewer_id": q["viewer"],
            "viewer_name": viewer_staff["name"] if viewer_staff else q["viewer"],
            "viewer_role": viewer_staff["role"] if viewer_staff else "unknown",
            "task_title": task["title"] if task else q["task"],
            "task_summary": task["summary"] if task else "",
        }

        ag = scored.get("agreement")
        if ag:
            base_doc = ctx.docs_by_id.get(ag["source"])
            resolved["agreement_title"] = self._human_agreement_label(base_doc["title"]) if base_doc else ag["source"]
            resolved["cutoff_display"] = self._human_time(parse_ts(ag["cutoff"]))
            resolved["rider_details"] = [
                {
                    "id": rid,
                    "title": ctx.docs_by_id[rid]["title"] if rid in ctx.docs_by_id else rid,
                    "series": ctx.docs_by_id[rid].get("series") if rid in ctx.docs_by_id else None,
                }
                for rid in ag["riders"]
            ]

        pr = scored.get("price")
        if pr:
            q_doc = ctx.docs_by_id.get(pr["quote"])
            mail_doc = next((m for m in ctx.raw_tables.get("mail", []) if m["id"] == pr["letter"]), None)
            resolved["quote_title"] = q_doc["title"] if q_doc else pr["quote"]
            resolved["quote_revision"] = q_doc.get("revision") if q_doc else None
            resolved["letter_subject"] = mail_doc["subject"] if mail_doc else pr["letter"]
            resolved["letter_sender"] = mail_doc["sender"] if mail_doc else None
            resolved["letter_at"] = self._human_time(parse_ts(mail_doc["at"])) if mail_doc else None

        ap = scored.get("approval")
        if ap:
            pol_doc = next((p for p in ctx.raw_tables.get("policy", []) if p["id"] == ap["policy"]), None)
            vp_so = next((s for s in ctx.raw_tables.get("signoffs", []) if s["id"] == ap["vp"]), None) if ap["vp"] else None
            fin_so = next((s for s in ctx.raw_tables.get("signoffs", []) if s["id"] == ap["finance"]), None) if ap["finance"] else None
            inst_chat = next((c for c in ctx.raw_tables.get("chat", []) if c["id"] == ap["instruction"]), None) if ap["instruction"] else None
            resolved["vp_name"] = self._staff_name(ctx, org, pol_doc["vp"]) if pol_doc else None
            resolved["finance_name"] = self._staff_name(ctx, org, pol_doc["finance"]) if pol_doc else None
            resolved["policy_max_bps"] = pol_doc["max_bps"] if pol_doc else None
            resolved["policy_year_one_limit"] = pol_doc["year_one_limit"] if pol_doc else None
            resolved["policy_note"] = pol_doc["note"] if pol_doc else None
            resolved["vp_decision"] = vp_so["decision"] if vp_so else None
            resolved["finance_decision"] = fin_so["decision"] if fin_so else None
            resolved["instruction_text"] = inst_chat["text"] if inst_chat else None
            resolved["instruction_at"] = self._human_time(parse_ts(inst_chat["at"])) if inst_chat else None

        fu = scored.get("followup")
        if fu:
            resolved["owner_name"] = self._staff_name(ctx, org, fu["owner"])
            resolved["owner_label"] = self._staff_label(ctx, org, fu["owner"])
            resolved["due_display"] = self._human_time(parse_ts(fu["due"]))
            ho = next((h for h in ctx.raw_tables.get("handoffs", []) if h["id"] == fu["handoff"]), None) if fu["handoff"] else None
            resolved["handoff_status"] = ho["status"] if ho else None
            resolved["handoff_at"] = self._human_time(parse_ts(ho["at"])) if ho else None
            rec_mail = next((m for m in ctx.raw_tables.get("mail", []) if m["id"] == fu["receipt"]), None) if fu["receipt"] else None
            if rec_mail:
                sender_staff = ctx.resolve_staff_by_email(org, rec_mail["sender"])
                resolved["receipt_sender_name"] = sender_staff["name"] if sender_staff else rec_mail["sender"]
                resolved["receipt_to"] = rec_mail["to"]
                resolved["receipt_at"] = self._human_time(parse_ts(rec_mail["at"]))
                resolved["receipt_first_line"] = rec_mail["body"].splitlines()[0] if rec_mail["body"] else ""

        nx = scored.get("next")
        if nx:
            resolved["ring_display"] = self._human_time(parse_ts(nx["ring"])) if nx.get("ring") else None
        if nx and nx.get("ledger"):
            rem = next((r for r in ctx.raw_tables.get("reminders", []) if r["id"] == nx["ledger"]), None)
            if rem:
                resolved["ledger_status"] = rem["status"]
                resolved["ledger_owner_name"] = self._staff_name(ctx, org, rem["owner"])

        return resolved

    def get_questions(
        self,
        dataset_id: str,
        search: Optional[str] = None,
        category: Optional[str] = None,
        access: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> Dict[str, Any]:
        ctx, qs = self._ensure_loaded(dataset_id)
        cached = self._question_summaries.get(dataset_id)
        if cached is None:
            cached = self._build_question_summaries(ctx, qs)
            self._question_summaries[dataset_id] = cached

        search_lower = search.lower().strip() if search else None
        filtered: List[Dict[str, Any]] = []
        for row in cached:
            if category and category != "all" and row["category"] != category:
                continue
            if access == "granted" and not row["access_granted"]:
                continue
            if access == "denied" and row["access_granted"]:
                continue
            if search_lower:
                hay = (
                    f"{row['id']} {row['text']} {row['task']} {row['category']} "
                    f"{row['viewer_name']} {row['owner_name'] or ''} {row['lot'] or ''} {row['agreement_label'] or ''}"
                ).lower()
                if search_lower not in hay:
                    continue
            filtered.append(row)

        total = len(filtered)
        page_rows = filtered[offset: offset + limit]
        q_by_id = {q["id"]: q for q in qs}
        items = [
            {
                **row,
                "explanation": explain_question(q_by_id[row["id"]], ctx)["summary"],
            }
            for row in page_rows
        ]
        return {"total": total, "items": items}

    def get_question_detail(self, dataset_id: str, question_id: str) -> Dict[str, Any]:
        ctx, qs = self._ensure_loaded(dataset_id)
        q = next((item for item in qs if item["id"] == question_id), None)
        if q is None:
            raise AppError(f"Question {question_id!r} not found in dataset {dataset_id}.", status_code=404)
        exp = explain_question(q, ctx)
        exp["question"] = q
        exp["at_display"] = self._human_time(parse_ts(q["at"]))
        exp["resolved"] = self._resolve_scored_metadata(ctx, q, exp["scored"])
        return exp

    def start_run(self, dataset_id: str, run_checker: bool = True) -> Dict[str, Any]:
        resolve_safe_dataset_dir(settings.data_root, dataset_id)
        out_name = f"output_{dataset_id}.jsonl" if dataset_id not in ("1000", "10000") else ("pilot.jsonl" if dataset_id == "1000" else "rollout.jsonl")
        out_path = resolve_safe_output_path(settings.outputs_root, out_name)

        with self._lock:
            if out_name in self._active_output_locks:
                raise AppError(f"A run writing to {out_name} is already in progress.", status_code=409)
            self._active_output_locks.add(out_name)

        ctx, _ = self._ensure_loaded(dataset_id)
        run_id = uuid.uuid4().hex[:12]
        with self._lock:
            same_ds_count = sum(1 for r in self._runs.values() if r["dataset_id"] == dataset_id) + 1
        ds_label = f"Company Size {len(ctx.staff_by_id):,}"
        started_dt = datetime.now()
        run_name = f"{ds_label} — Run #{same_ds_count} ({started_dt.strftime('%I:%M:%S %p').lstrip('0')})"
        run_record: Dict[str, Any] = {
            "run_id": run_id,
            "run_name": run_name,
            "dataset_id": dataset_id,
            "status": "running",
            "total_questions": 0,
            "processed_questions": 0,
            "progress_pct": 0.0,
            "output_file": str(out_path),
            "output_filename": out_name,
            "checker": None,
            "started_at": started_dt.isoformat(timespec="seconds"),
            "completed_at": None,
            "elapsed_seconds": None,
            "rows": [],
            "error": None,
            "cancelled": False,
        }
        with self._lock:
            self._runs[run_id] = run_record

        thread = threading.Thread(
            target=self._execute_run,
            args=(run_id, dataset_id, out_path, out_name, run_checker),
            daemon=True,
        )
        thread.start()
        return self._public_run_summary(run_record)

    def _execute_run(
        self,
        run_id: str,
        dataset_id: str,
        out_path: Path,
        out_name: str,
        run_checker: bool,
    ) -> None:
        t0 = time.perf_counter()
        try:
            ctx, qs = self._ensure_loaded(dataset_id)
            run = self._runs[run_id]
            run["total_questions"] = len(qs)
            rows_out: List[Dict[str, Any]] = []

            tmp_path = out_path.with_suffix(".jsonl.tmp")
            with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
                for idx, q in enumerate(qs, start=1):
                    if run["cancelled"]:
                        run["status"] = "cancelled"
                        return
                    scored = answer(q, ctx)
                    payload = {"q": q["id"], **{g: scored[g] for g in GROUPS}}
                    validate_scored_row(payload)
                    handle.write(json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n")
                    ag_doc = ctx.docs_by_id.get(scored["agreement"]["source"]) if scored.get("agreement") else None
                    rows_out.append({
                        "q": q["id"],
                        "viewer_name": self._staff_name(ctx, q["org"], q["viewer"]),
                        "owner_name": self._staff_name(ctx, q["org"], scored["followup"]["owner"]) if scored.get("followup") else None,
                        "agreement_label": self._human_agreement_label(ag_doc["title"]) if ag_doc else None,
                        "category": scored["next"]["action"] if scored["next"] else "access_denied",
                        "scored": scored,
                    })
                    run["processed_questions"] = idx
                    run["progress_pct"] = round((idx / max(1, len(qs))) * 100.0, 1)

            tmp_path.replace(out_path)

            checker_result = None
            if run_checker:
                checker_result = self._invoke_official_checker(dataset_id, out_path)

            run["rows"] = rows_out
            run["checker"] = checker_result
            run["status"] = "completed"
        except Exception as exc:  # noqa: BLE001
            self._runs[run_id]["status"] = "failed"
            self._runs[run_id]["error"] = str(exc)
        finally:
            self._runs[run_id]["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
            self._runs[run_id]["completed_at"] = datetime.now().isoformat(timespec="seconds")
            with self._lock:
                self._active_output_locks.discard(out_name)

    def _invoke_official_checker(self, dataset_id: str, output_path: Path) -> Dict[str, Any]:
        checker_script = settings.renewal_root / "check.py"
        proc = subprocess.run(
            [sys.executable, str(checker_script), "renewal", dataset_id, str(output_path)],
            cwd=str(settings.renewal_root),
            capture_output=True,
            text=True,
            timeout=60,
        )
        stdout_lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        passed = proc.returncode == 0
        summary_line = stdout_lines[0] if stdout_lines else ""
        groups_line = stdout_lines[1] if len(stdout_lines) > 1 else ""
        score_line = stdout_lines[2] if len(stdout_lines) > 2 else ""

        score_value = None
        if "/" in score_line and "|" in score_line:
            try:
                score_value = float(score_line.split("|")[-1].strip().split("/")[0])
            except ValueError:
                score_value = None

        failed_cases = [line.replace("Inspect ", "") for line in stdout_lines if line.startswith("Inspect ")]
        return {
            "passed": passed,
            "exit_code": proc.returncode,
            "score": score_value,
            "max_score": 20.0,
            "summary": summary_line,
            "groups_breakdown": groups_line,
            "score_line": score_line,
            "failed_cases": failed_cases,
            "raw_output": "\n".join(stdout_lines),
            "stderr": proc.stderr.strip(),
        }

    def cancel_run(self, run_id: str) -> Dict[str, Any]:
        run = self._runs.get(run_id)
        if run is None:
            raise AppError(f"Run {run_id!r} not found.", status_code=404)
        run["cancelled"] = True
        return self._public_run_summary(run)

    def get_run_status(self, run_id: str) -> Dict[str, Any]:
        run = self._runs.get(run_id)
        if run is None:
            raise AppError(f"Run {run_id!r} not found.", status_code=404)
        return self._public_run_summary(run)

    def get_run_results(self, run_id: str) -> Dict[str, Any]:
        run = self._runs.get(run_id)
        if run is None:
            raise AppError(f"Run {run_id!r} not found.", status_code=404)
        summary = self._public_run_summary(run)
        summary["rows"] = run["rows"]
        return summary

    def get_run_output_path(self, run_id: str) -> Path:
        run = self._runs.get(run_id)
        if run is None:
            raise AppError(f"Run {run_id!r} not found.", status_code=404)
        path = Path(run["output_file"])
        if not path.exists():
            raise AppError("Output file has not been generated yet.", status_code=404)
        return path

    def list_runs(self) -> List[Dict[str, Any]]:
        return [self._public_run_summary(r) for r in reversed(list(self._runs.values()))]

    @staticmethod
    def _public_run_summary(run: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in run.items() if k != "rows"}

    def list_evidence(
        self,
        dataset_id: str,
        kind: Optional[str] = None,
        room: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        ctx, _ = self._ensure_loaded(dataset_id)
        records: List[Dict[str, Any]] = []

        table_map = {
            "documents": ("documents", "documents.jsonl"),
            "mail": ("mail", "mail.jsonl"),
            "signoffs": ("signoffs", "signoffs.jsonl"),
            "handoffs": ("handoffs", "handoffs.jsonl"),
            "chat": ("chat", "chat.jsonl"),
            "reminders": ("reminders", "reminders.jsonl"),
            "policy": ("policy", "policy.jsonl"),
            "access": ("access", "access.jsonl"),
        }
        selected_tables = [table_map[kind]] if kind in table_map else list(table_map.values())
        q_lower = search.lower().strip() if search else None

        for table_key, source_file in selected_tables:
            for row in ctx.raw_tables.get(table_key, []):
                if room and row.get("room") != room:
                    continue
                if q_lower:
                    blob = json.dumps(row, ensure_ascii=False).lower()
                    if q_lower not in blob:
                        continue
                actor_id = row.get("writer") or row.get("by") or row.get("to") or row.get("owner") or row.get("viewer") or row.get("author")
                actor_name = self._staff_label(ctx, row.get("org", ""), actor_id) if actor_id else None
                parsed_fields: Dict[str, Any] = {}
                if table_key == "documents":
                    parsed_fields = {
                        "Kind": row.get("kind"),
                        "Status": row.get("status"),
                        "Title": row.get("title"),
                        "Lot": row.get("lot"),
                        "Series": row.get("series"),
                        "Revision": row.get("revision"),
                        "Effective": row.get("effective"),
                        "Access Ends": row.get("access_ends"),
                        "Body": row.get("text"),
                    }
                elif table_key == "mail":
                    sender_st = ctx.resolve_staff_by_email(row.get("org", ""), row.get("sender", ""))
                    parsed_fields = {
                        "Delivery": row.get("delivery"),
                        "From": f"{sender_st['name']} ({row.get('sender')})" if sender_st else row.get("sender"),
                        "To": row.get("to"),
                        "Subject": row.get("subject"),
                        "Attachments": ", ".join(row.get("files") or []) or "None",
                        "Body": row.get("body"),
                    }
                elif table_key == "signoffs":
                    q_doc = ctx.docs_by_id.get(row.get("quote", ""))
                    parsed_fields = {
                        "Officer": actor_name,
                        "Decision": row.get("decision"),
                        "Quote": f"{q_doc['title']} ({row.get('quote')})" if q_doc else row.get("quote"),
                    }
                elif table_key == "handoffs":
                    parsed_fields = {
                        "Assigned To": actor_name,
                        "Status": row.get("status"),
                        "Task": row.get("task"),
                    }
                elif table_key == "chat":
                    parsed_fields = {
                        "Writer": actor_name,
                        "Message": row.get("text"),
                        "Linked Task": row.get("link"),
                    }
                elif table_key == "policy":
                    parsed_fields = {
                        "VP": self._staff_label(ctx, row.get("org", ""), row.get("vp")),
                        "Finance": self._staff_label(ctx, row.get("org", ""), row.get("finance")),
                        "Max Increase": f"{row.get('max_bps', 0) / 100:.2f}% ({row.get('max_bps')} bps)",
                        "Year-One Ceiling": f"INR {row.get('year_one_limit', 0):,}",
                        "Note": row.get("note"),
                    }
                elif table_key == "reminders":
                    parsed_fields = {
                        "Owner": actor_name,
                        "Status": row.get("status"),
                        "Due": row.get("due"),
                        "Task": row.get("task"),
                    }
                elif table_key == "access":
                    parsed_fields = {
                        "Viewer": actor_name,
                        "State": row.get("state"),
                        "Room": row.get("room"),
                    }

                records.append({
                    "id": row["id"],
                    "table": table_key,
                    "source_file": source_file,
                    "org": row.get("org"),
                    "room": row.get("room"),
                    "at": self._human_time(parse_ts(row["at"])) if row.get("at") else None,
                    "actor_name": actor_name,
                    "summary": (
                        row.get("title")
                        or row.get("subject")
                        or row.get("text")
                        or (f"{actor_name}: {row.get('decision')}" if row.get("decision") and actor_name else None)
                        or (f"{actor_name}: {row.get('status')}" if row.get("status") and actor_name else None)
                        or (f"{actor_name}: {row.get('state')}" if row.get("state") and actor_name else None)
                        or row["id"]
                    ),
                    "parsed_fields": {k: v for k, v in parsed_fields.items() if v is not None and v != ""},
                    "record": row,
                })
                if len(records) >= limit:
                    break
            if len(records) >= limit:
                break

        return {"total_returned": len(records), "items": records}

    def get_evidence_by_id(self, dataset_id: str, evidence_id: str) -> Dict[str, Any]:
        ctx, _ = self._ensure_loaded(dataset_id)
        for table_key in REQUIRED_TABLES:
            for row in ctx.raw_tables.get(table_key, []):
                if row["id"] == evidence_id:
                    return {
                        "id": evidence_id,
                        "table": table_key,
                        "source_file": f"{table_key}.jsonl",
                        "record": row,
                    }
        raise AppError(f"Evidence {evidence_id!r} not found in dataset {dataset_id}.", status_code=404)

    def get_timeline(self, dataset_id: str, task_id: Optional[str] = None, snapshot_at: Optional[str] = None) -> Dict[str, Any]:
        ctx, qs = self._ensure_loaded(dataset_id)
        if not task_id:
            task_counts: Dict[str, int] = {}
            for q in qs:
                task_counts[q["task"]] = task_counts.get(q["task"], 0) + 1
            task_id = max(task_counts, key=lambda k: task_counts[k]) if task_counts else qs[0]["task"]

        task = ctx.tasks_by_id.get(task_id)
        if task is None:
            raise AppError(f"Task {task_id!r} not found.", status_code=404)

        org = task["org"]
        room = task["room"]
        cutoff_dt = parse_ts(snapshot_at) if snapshot_at else None

        events: List[Dict[str, Any]] = []
        for table_key, rows in (
            ("documents", ctx.docs_by_room.get((org, room), [])),
            ("mail", ctx.mail_by_room.get((org, room), [])),
            ("chat", ctx.chat_by_task.get((org, room, task_id), [])),
            ("handoffs", ctx.handoffs_by_task.get((org, room, task_id), [])),
            ("policy", ctx.policy_by_room.get((org, room), [])),
            ("reminders", ctx.reminders_by_task.get((org, room, task_id), [])),
        ):
            for r in rows:
                if cutoff_dt is not None and r["_at"] > cutoff_dt:
                    continue
                actor_id = r.get("writer") or r.get("to") or r.get("owner") or r.get("author")
                actor_name = self._staff_label(ctx, org, actor_id) if actor_id else None
                if table_key == "mail":
                    st = ctx.resolve_staff_by_email(org, r.get("sender", ""))
                    actor_name = f"{st['name']} ({st['role']})" if st else r.get("sender")
                events.append({
                    "id": r["id"],
                    "table": table_key,
                    "at": self._human_time(r["_at"]),
                    "sort_at": format_ist(r["_at"]),
                    "raw_at": r["at"],
                    "actor": actor_name,
                    "title": r.get("title") or r.get("subject") or (f"Handoff {r.get('status')}" if table_key == "handoffs" else None) or (f"Reminder {r.get('status')}" if table_key == "reminders" else None) or table_key,
                    "detail": (
                        r.get("text")
                        or r.get("body")
                        or r.get("note")
                        or (f"To {actor_name}" if table_key == "handoffs" else "")
                        or f"{r.get('status', '')} {r.get('to', '')}".strip()
                    ),
                    "record": {k: v for k, v in r.items() if not k.startswith("_")},
                })

        # Also include signoffs for quotes in this room
        for q_doc in ctx.docs_by_room.get((org, room), []):
            if q_doc["kind"] == "quotation":
                for s in ctx.signoffs_by_quote.get((org, room, q_doc["id"]), []):
                    if cutoff_dt is not None and s["_at"] > cutoff_dt:
                        continue
                    officer = self._staff_label(ctx, org, s["by"])
                    events.append({
                        "id": s["id"],
                        "table": "signoffs",
                        "at": self._human_time(s["_at"]),
                        "sort_at": format_ist(s["_at"]),
                        "raw_at": s["at"],
                        "actor": officer,
                        "title": f"Sign-off: {s['decision']} on {q_doc['title']}",
                        "detail": f"{officer} recorded '{s['decision']}' on quote {q_doc['title']}.",
                        "record": {k: v for k, v in s.items() if not k.startswith("_")},
                    })

        events.sort(key=lambda e: (e["sort_at"], e["id"]))
        task_questions = []
        for q in qs:
            if q["task"] != task_id:
                continue
            sc = answer(q, ctx)
            task_questions.append({
                "id": q["id"],
                "at": self._human_time(parse_ts(q["at"])),
                "sort_at": format_ist(parse_ts(q["at"])),
                "raw_at": q["at"],
                "viewer": q["viewer"],
                "viewer_name": self._staff_label(ctx, org, q["viewer"]),
                "owner_name": self._staff_label(ctx, org, sc["followup"]["owner"]) if sc.get("followup") else None,
                "text": q["text"],
                "scored": sc,
            })
        task_questions.sort(key=lambda q: q["sort_at"])

        return {
            "dataset_id": dataset_id,
            "task_id": task_id,
            "room": room,
            "org": org,
            "snapshot_at": self._human_time(cutoff_dt) if cutoff_dt else None,
            "snapshots": task_questions,
            "events": events,
        }

    def simulate_change_and_replay(
        self,
        dataset_id: str,
        question_id: str,
        scenario: str,
    ) -> Dict[str, Any]:
        """Safely simulate a live record change or duplicate replay on an in-memory scoped copy."""
        ctx, qs = self._ensure_loaded(dataset_id)
        q = next((item for item in qs if item["id"] == question_id), None)
        if q is None:
            raise AppError(f"Question {question_id!r} not found in dataset {dataset_id}.", status_code=404)

        before_scored = answer(q, ctx)
        if before_scored.get("agreement") is None:
            raise AppError("Cannot simulate operational changes on an access-denied snapshot.", status_code=400)

        org = q["org"]
        task = ctx.tasks_by_id[q["task"]]
        room = task["room"]
        q_at_dt = parse_ts(q["at"])
        q_at_iso = format_ist(q_at_dt)
        q_at_12h = self._human_time(q_at_dt)

        # Build a clean in-memory scoped copy for (org, room) so official files & cache stay immutable
        scoped_tables: Dict[str, List[Dict[str, Any]]] = {
            "staff": [
                {k: v for k, v in s.items() if not k.startswith("_")}
                for s in ctx.raw_tables.get("staff", [])
                if s.get("org") == org
            ],
            "tasks": [{k: v for k, v in task.items() if not k.startswith("_")}],
            "access": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.access_by_key.get((org, room, q["viewer"]), [])
            ],
            "documents": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.docs_by_room.get((org, room), [])
            ],
            "mail": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.mail_by_room.get((org, room), [])
            ],
            "signoffs": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for doc in ctx.docs_by_room.get((org, room), [])
                if doc["kind"] == "quotation"
                for r in ctx.signoffs_by_quote.get((org, room, doc["id"]), [])
            ],
            "chat": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.chat_by_task.get((org, room, task["id"]), [])
            ],
            "handoffs": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.handoffs_by_task.get((org, room, task["id"]), [])
            ],
            "policy": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.policy_by_room.get((org, room), [])
            ],
            "reminders": [
                {k: v for k, v in r.items() if not k.startswith("_")}
                for r in ctx.reminders_by_task.get((org, room, task["id"]), [])
            ],
        }

        cur_owner_id = before_scored["followup"]["owner"]
        cur_owner_staff = ctx.resolve_staff(org, cur_owner_id)
        lot = before_scored["agreement"]["lot"]
        desk = before_scored["agreement"]["desk"]
        sup_sender = ctx.docs_by_id[before_scored["agreement"]["source"]].get("text", "")
        pol_doc = next((p for p in ctx.raw_tables.get("policy", []) if p["id"] == before_scored["approval"]["policy"]), None)

        injected_summary = ""
        if scenario == "deliver_hold_email":
            sender_email = cur_owner_staff["email"] if cur_owner_staff else f"{cur_owner_id}@example.com"
            scoped_tables["mail"].append({
                "id": "sim_hold_mail_zzz",
                "org": org,
                "room": room,
                "at": q_at_iso,
                "thread": "sim_thread",
                "sender": sender_email,
                "to": desk,
                "subject": f"HOLD {lot} confirmation",
                "body": f"HOLD {lot} / Confirmed capacity for all 12 night-shift buses.",
                "delivery": "delivered",
                "files": [],
            })
            injected_summary = f"Delivered email from {cur_owner_staff['name'] if cur_owner_staff else cur_owner_id} to {desk} with 'HOLD {lot} / ...' at {q_at_12h}"
        elif scenario in ("accept_handoff", "proposed_handoff"):
            candidates = [
                s for s in scoped_tables["staff"]
                if s["id"] != cur_owner_id and s.get("active", True) and s.get("role") in ("lead", "backup", "buyer")
            ]
            new_owner = candidates[0] if candidates else {"id": cur_owner_id, "name": cur_owner_staff["name"] if cur_owner_staff else cur_owner_id}
            ho_status = "accepted" if scenario == "accept_handoff" else "proposed"
            scoped_tables["handoffs"].append({
                "id": f"sim_handoff_{ho_status}",
                "org": org,
                "room": room,
                "at": q_at_iso,
                "task": task["id"],
                "to": new_owner["id"],
                "status": ho_status,
            })
            injected_summary = (
                f"{'Accepted' if ho_status == 'accepted' else 'Proposed'} handoff assigning "
                f"{task['title']} to {new_owner['name']} at {q_at_12h}"
            )
        elif scenario == "vp_pause_contact":
            vp_id = pol_doc["vp"] if pol_doc else q["viewer"]
            vp_name = self._staff_name(ctx, org, vp_id)
            scoped_tables["chat"].append({
                "id": "sim_vp_pause_zzz",
                "org": org,
                "room": room,
                "at": q_at_iso,
                "writer": vp_id,
                "link": task["id"],
                "text": "Pause supplier contact pending executive review.",
            })
            injected_summary = f"VP instruction from {vp_name}: 'Pause supplier contact pending executive review.' at {q_at_12h}"
        elif scenario == "internal_done_chat":
            sender_id = cur_owner_id or q["viewer"]
            sender_name = self._staff_name(ctx, org, sender_id)
            scoped_tables["chat"].append({
                "id": "sim_chat_done_zzz",
                "org": org,
                "room": room,
                "at": q_at_iso,
                "writer": sender_id,
                "link": task["id"],
                "text": f"Done. Buses for {lot} are booked.",
            })
            injected_summary = f"Internal chat from {sender_name}: 'Done. Buses for {lot} are booked.' at {q_at_12h}"
        elif scenario == "draft_or_wrong_desk":
            sender_email = cur_owner_staff["email"] if cur_owner_staff else f"{cur_owner_id}@example.com"
            personal_email = next((ln.split("Only offers from ")[1].split(" count.")[0] for ln in sup_sender.splitlines() if "Only offers from " in ln), "personal@supplier.example")
            scoped_tables["mail"].extend([
                {
                    "id": "sim_draft_mail_zzz",
                    "org": org,
                    "room": room,
                    "at": q_at_iso,
                    "thread": "sim_thread",
                    "sender": sender_email,
                    "to": desk,
                    "subject": "Draft HOLD",
                    "body": f"HOLD {lot} / Draft capacity hold.",
                    "delivery": "draft",
                    "files": [],
                },
                {
                    "id": "sim_personal_mail_zzz",
                    "org": org,
                    "room": room,
                    "at": q_at_iso,
                    "thread": "sim_thread",
                    "sender": sender_email,
                    "to": personal_email,
                    "subject": "Personal reply HOLD",
                    "body": f"HOLD {lot} / Sent to personal address.",
                    "delivery": "delivered",
                    "files": [],
                },
            ])
            injected_summary = f"Injected 1 draft HOLD to {desk} and 1 delivered HOLD to personal address ({personal_email}) at {q_at_12h}"
        elif scenario == "future_record_hidden":
            future_dt = q_at_dt + timedelta(minutes=10)
            future_iso = format_ist(future_dt)
            sender_email = cur_owner_staff["email"] if cur_owner_staff else f"{cur_owner_id}@example.com"
            scoped_tables["mail"].append({
                "id": "sim_future_hold_zzz",
                "org": org,
                "room": room,
                "at": future_iso,
                "thread": "sim_thread",
                "sender": sender_email,
                "to": desk,
                "subject": "Future HOLD email",
                "body": f"HOLD {lot} / Delivered 10 minutes after snapshot.",
                "delivery": "delivered",
                "files": [],
            })
            injected_summary = f"Injected a valid delivered HOLD email timestamped in the future ({self._human_time(future_dt)} > {q_at_12h})"
        elif scenario == "duplicate_replay":
            injected_summary = f"Replayed identical snapshot request twice at {q_at_12h} with zero duplicate events created."
        else:
            raise AppError(f"Unknown simulation scenario: {scenario!r}", status_code=400)

        t0 = time.perf_counter()
        sim_ctx = prepare(scoped_tables)
        after_scored = answer(q, sim_ctx)
        replay_scored = answer(q, sim_ctx)
        recompute_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        before_notes = set(explain_question(q, ctx).get("rejected_evidence", []))
        after_notes = [
            n for n in explain_question(q, sim_ctx).get("rejected_evidence", [])
            if n not in before_notes
        ]

        def _snap_view(sc: Dict[str, Any], use_ctx: RenewalContext) -> Dict[str, Any]:
            nx = sc["next"]
            fu = sc["followup"]
            ap = sc["approval"]
            return {
                "owner_name": self._staff_label(use_ctx, org, fu["owner"]),
                "reservation_state": fu["state"],
                "booked": bool(fu["receipt"]),
                "receipt_id": fu["receipt"],
                "paused": ap["paused"],
                "cleared": ap["cleared"],
                "action": nx["action"],
                "reminder": nx["reminder"],
                "ring_display": self._human_time(parse_ts(nx["ring"])) if nx.get("ring") else None,
                "ledger": nx["ledger"],
            }

        before_view = _snap_view(before_scored, ctx)
        after_view = _snap_view(after_scored, sim_ctx)

        field_labels = [
            ("owner_name", "Responsible Owner"),
            ("reservation_state", "Reservation State"),
            ("booked", "Buses Reserved"),
            ("paused", "VP Contact Paused"),
            ("action", "Next Action"),
            ("reminder", "Reminder Proposal"),
            ("ring_display", "Reminder Time"),
        ]
        changes = []
        for key, label in field_labels:
            b_val = before_view[key]
            a_val = after_view[key]
            if b_val != a_val:
                changes.append({
                    "field": label,
                    "before": str(b_val) if b_val is not None else "None",
                    "after": str(a_val) if a_val is not None else "None",
                })

        return {
            "dataset_id": dataset_id,
            "question_id": question_id,
            "scenario": scenario,
            "snapshot_at": q_at_12h,
            "injected_summary": injected_summary,
            "recompute_ms": recompute_ms,
            "idempotent_replay_verified": after_scored == replay_scored,
            "rejected_notes": after_notes,
            "before": before_view,
            "after": after_view,
            "changes": changes,
        }


challenge_service = ChallengeService()

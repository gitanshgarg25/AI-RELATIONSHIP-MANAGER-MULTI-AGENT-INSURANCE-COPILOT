"""Clean, minimal 6-page Streamlit interface for the AI Insurance Assistant."""

import pandas as pd
import streamlit as st
from api_client import BackendClient

st.set_page_config(
    page_title="AI Insurance Assistant — Relationship Manager",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; max-width: 1240px; }
    [data-testid="stSidebar"] { background-color: #FFFFFF; border-right: 1px solid #E2E8F0; }
    .metric-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
        padding: 1rem 1.15rem; margin-bottom: 0.5rem;
    }
    .metric-label { color: #64748B; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
    .metric-value { color: #0F172A; font-size: 1.7rem; font-weight: 700; margin-top: 0.25rem; }
    .badge {
        display: inline-block; padding: 0.16rem 0.52rem; border-radius: 999px;
        font-size: 0.72rem; font-weight: 600; margin-right: 0.3rem;
    }
    .badge-demo { background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; }
    .badge-live { background: #DCFCE7; color: #166534; border: 1px solid #BBF7D0; }
    .badge-info { background: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE; }
    .badge-warn { background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA; }
    .note-box {
        background: #F1F5F9; border: 1px solid #E2E8F0; border-radius: 8px;
        padding: 0.65rem 0.9rem; color: #334155; font-size: 0.85rem; margin-bottom: 1rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def kpi_card(label: str, value: str) -> None:
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div></div>',
        unsafe_allow_html=True,
    )


client = BackendClient()
try:
    health = client.health()
except Exception as exc:
    st.error(
        f"Cannot connect to FastAPI backend at `{client.base_url}`.\n\n"
        f"Start it with: `PYTHONPATH=backend uvicorn app.main:app --reload --port 8000`\n\nDetails: {exc}"
    )
    st.stop()

is_demo = health.get("llm_mode", "demonstration") == "demonstration"

with st.sidebar:
    st.markdown("### AI Insurance Assistant")
    st.caption("Relationship Manager Workspace")
    st.markdown(
        '<span class="badge badge-demo">DEMO MODE (No LLM Key)</span>'
        if is_demo
        else f'<span class="badge badge-live">{health.get("llm_mode").upper()}</span>',
        unsafe_allow_html=True,
    )
    st.divider()
    page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "AI Insurance Assistant",
            "Policy Document Library",
            "Product Comparison",
            "Customer Records",
            "Follow-up Drafts",
        ],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption(
        "All products, policy PDFs, and customers are fictional demonstration data. "
        "Not connected to InsuranceDekho or any real insurer."
    )


# ---------------------------------------------------------------------------
# 1. Dashboard
# ---------------------------------------------------------------------------
if page == "Dashboard":
    st.title("Dashboard")
    st.markdown(
        '<div class="note-box">'
        + (
            "Running in <strong>Demonstration Mode</strong> (no live LLM API key configured). "
            "PDF search, product comparison, SQLite customer records, tool calling, and follow-up "
            "draft approvals all run against real stored data."
            if is_demo
            else f"Connected to live LLM provider: <strong>{health.get('llm_mode')}</strong>."
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    data = client.get_dashboard()
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        kpi_card("Customer Records", str(data["total_customers"]))
    with c2:
        kpi_card("Conversations", str(data["total_conversations"]))
    with c3:
        kpi_card("Policy Documents", str(data["documents_indexed"]))
    with c4:
        kpi_card("Demo Products", str(data["total_products"]))
    with c5:
        kpi_card("Pending Drafts", str(data["pending_approvals"]))

    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Recent Drafts Pending Review")
        recent = data.get("recent_approvals") or []
        if recent:
            st.dataframe(
                pd.DataFrame(recent)[["title", "status", "created_at"]],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No pending drafts right now.")

    with right:
        st.subheader("Latest Automated Evaluation")
        latest_eval = data.get("latest_evaluation")
        if latest_eval:
            st.metric(
                "Tests Passed",
                f"{latest_eval['passed_cases']} / {latest_eval['total_cases']}",
            )
            st.caption(
                f"Mode: `{latest_eval['llm_mode']}` | Run `python backend/scripts/run_eval.py` to refresh."
            )
        else:
            st.info("Run `python backend/scripts/run_eval.py` to generate an evaluation report.")


# ---------------------------------------------------------------------------
# 2. AI Insurance Assistant
# ---------------------------------------------------------------------------
elif page == "AI Insurance Assistant":
    st.title("AI Insurance Assistant")
    st.caption(
        "Single AI assistant with document search (RAG), product comparison, SQLite customer memory, "
        "and human-reviewed follow-up drafts."
    )

    customers = client.list_customers()
    cust_options = {"No customer linked": None}
    for c in customers:
        cust_options[f"{c['full_name']} ({c.get('preferred_category') or 'general'})"] = c["id"]

    col_a, col_b = st.columns([2.2, 0.8])
    with col_a:
        chosen_cust_label = st.selectbox("Customer Context (Optional)", list(cust_options.keys()))
        chosen_cust_id = cust_options[chosen_cust_label]
    with col_b:
        st.write("")
        if st.button("New Chat", use_container_width=True):
            st.session_state["chat_conversation_id"] = None
            st.session_state["chat_history"] = []
            st.rerun()

    st.session_state.setdefault("chat_history", [])
    st.session_state.setdefault("chat_conversation_id", None)

    st.caption("Try asking:")
    qcols = st.columns(4)
    samples = [
        ("Waiting Period", "What is the pre-existing disease waiting period in DemoCare Shield Plus?"),
        ("Compare Plans", "Compare DemoCare Shield Plus vs DemoBharat Care Essential."),
        ("Suicide Clause", "Explain the suicide clause in DemoLife Pure Protect term insurance."),
        ("Draft Follow-up", "Draft a follow-up email for a 32 year old looking for 10 lakh health insurance."),
    ]
    clicked_prompt = None
    for col, (lbl, txt) in zip(qcols, samples):
        with col:
            if st.button(lbl, use_container_width=True):
                clicked_prompt = txt

    for entry in st.session_state["chat_history"]:
        with st.chat_message(entry["role"]):
            st.markdown(entry["content"])
            meta = entry.get("meta")
            if entry["role"] == "assistant" and meta:
                if meta.get("comparison_table"):
                    st.dataframe(
                        pd.DataFrame(meta["comparison_table"]),
                        use_container_width=True,
                        hide_index=True,
                    )
                badges = [f'<span class="badge badge-info">Task: {meta.get("intent")}</span>']
                if meta.get("requires_human_approval"):
                    badges.append('<span class="badge badge-warn">Needs Human Review</span>')
                st.markdown(" ".join(badges), unsafe_allow_html=True)

                cits = meta.get("citations") or []
                tools = meta.get("tool_calls") or []
                if cits or tools:
                    with st.expander("Sources & Tools Used"):
                        if cits:
                            st.markdown("**Document Sources**")
                            for cit in cits:
                                st.markdown(
                                    f"- `{cit['document_name']}` (p.{cit['page']}, *{cit['section']}*)"
                                )
                        if tools:
                            st.markdown("**Python Tools Called**")
                            for t in tools:
                                status_txt = "OK" if t.get("success") else f"ERROR: {t.get('error')}"
                                st.markdown(f"- `{t.get('tool_name')}()` → {status_txt}")

    user_text = st.chat_input("Ask a policy question, compare plans, or draft a follow-up...")
    prompt = clicked_prompt or user_text
    if prompt:
        st.session_state["chat_history"].append({"role": "user", "content": prompt})
        with st.spinner("Thinking..."):
            resp = client.send_chat(
                message=prompt,
                conversation_id=st.session_state["chat_conversation_id"],
                customer_id=chosen_cust_id,
            )
        st.session_state["chat_conversation_id"] = resp["conversation_id"]
        st.session_state["chat_history"].append(
            {"role": "assistant", "content": resp["response"], "meta": resp}
        )
        st.rerun()


# ---------------------------------------------------------------------------
# 3. Policy Document Library
# ---------------------------------------------------------------------------
elif page == "Policy Document Library":
    st.title("Policy Document Library")
    st.caption("Upload PDF or TXT policy brochures (max 10 MB). Uploaded files are extracted, chunked, embedded, and searchable.")

    col_up, col_search = st.columns([1, 1.2])
    with col_up:
        st.subheader("Upload Policy Document")
        with st.form("upload_doc_form"):
            up_file = st.file_uploader("Choose PDF or TXT", type=["pdf", "txt"])
            up_title = st.text_input("Document Title (optional)")
            up_cat = st.selectbox("Category", ["health", "term", "motor", "general"])
            if st.form_submit_button("Upload & Index"):
                if not up_file:
                    st.warning("Please select a file first.")
                else:
                    try:
                        with st.spinner("Processing document..."):
                            rec = client.upload_document(up_file.name, up_file.getvalue(), up_title, up_cat)
                        st.success(f"Indexed `{rec['filename']}` ({rec['chunk_count']} chunks, {rec['page_count']} pages).")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with col_search:
        st.subheader("Search Indexed Documents")
        sq = st.text_input("Search query", placeholder="e.g. room rent limit, NCB, suicide clause")
        s_cat = st.selectbox("Filter Category", ["all", "health", "term", "motor", "general"])
        if st.button("Search", use_container_width=True) and sq.strip():
            hits = client.search_documents(sq.strip(), top_k=4, category=s_cat)
            if not hits:
                st.warning("No matching passages found.")
            for h in hits:
                st.markdown(f"**{h['title']}** (`{h['document_name']}`, p.{h['page']}, score `{h['score']:.2f}`)")
                st.info(h["passage"])

    st.divider()
    st.subheader("Indexed Documents")
    docs = client.list_documents()
    if docs:
        st.dataframe(
            pd.DataFrame(docs)[["filename", "title", "category", "page_count", "chunk_count", "is_synthetic", "indexed_at"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No policy documents indexed yet.")


# ---------------------------------------------------------------------------
# 4. Product Comparison
# ---------------------------------------------------------------------------
elif page == "Product Comparison":
    st.title("Product Comparison")
    st.caption("Compare fictional demonstration insurance products stored in SQLite. Missing fields are never fabricated.")

    products = client.list_products()
    prod_map = {f"{p['name']} ({p['category'].title()})": p for p in products}
    selected_labels = st.multiselect(
        "Select 2 to 5 products",
        list(prod_map.keys()),
        default=list(prod_map.keys())[:2] if len(prod_map) >= 2 else [],
        max_selections=5,
    )

    if len(selected_labels) >= 2:
        selected_ids = [prod_map[lbl]["id"] for lbl in selected_labels]
        cmp = client.compare_products(selected_ids)
        st.markdown(f'<div class="note-box">{cmp["notice"]}</div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(cmp["comparison_table"]), use_container_width=True, hide_index=True)

        if cmp.get("missing_information"):
            st.warning(
                "Missing data in catalog (not invented): "
                + "; ".join(f"**{k}**: {', '.join(v)}" for k, v in cmp["missing_information"].items())
            )

        if st.button("Ask AI to Explain Differences"):
            names = " vs ".join(prod_map[lbl]["name"] for lbl in selected_labels)
            with st.spinner("Generating explanation..."):
                res = client.send_chat(f"Compare {names} and explain the key differences.")
            st.markdown(res["response"])
    else:
        st.info("Select at least 2 products to compare.")


# ---------------------------------------------------------------------------
# 5. Customer Records
# ---------------------------------------------------------------------------
elif page == "Customer Records":
    st.title("Customer Records")
    st.caption("Basic SQLite storage for fictional customer details and notes. Sensitive IDs and passwords are blocked.")

    with st.expander("Add New Customer Record"):
        with st.form("create_customer"):
            c1, c2, c3 = st.columns(3)
            with c1:
                new_name = st.text_input("Full Name *")
                new_city = st.text_input("City", value="Bengaluru")
            with c2:
                new_age = st.number_input("Age", 18, 100, 30)
                new_cat = st.selectbox("Preferred Category", ["health", "term", "motor", "multiple"])
            with c3:
                new_budget = st.number_input("Annual Budget (INR)", min_value=0, value=25000, step=1000)
                new_notes = st.text_input("Notes")
            if st.form_submit_button("Save Customer"):
                if not new_name.strip():
                    st.warning("Full name is required.")
                else:
                    client.create_customer(
                        {
                            "full_name": new_name.strip(),
                            "age": int(new_age),
                            "city": new_city.strip() or None,
                            "preferred_category": new_cat,
                            "annual_budget_inr": float(new_budget) if new_budget > 0 else None,
                            "notes": new_notes.strip() or None,
                        }
                    )
                    st.success("Customer saved.")
                    st.rerun()

    customers = client.list_customers()
    if not customers:
        st.info("No customer records yet.")
    else:
        cust_map = {f"{c['full_name']} ({c.get('city') or '—'})": c for c in customers}
        chosen = cust_map[st.selectbox("Select Customer", list(cust_map.keys()))]

        tab_edit, tab_notes = st.tabs(["Edit Details", "Saved Notes"])
        with tab_edit:
            with st.form(f"edit_{chosen['id']}"):
                ec1, ec2, ec3 = st.columns(3)
                with ec1:
                    e_name = st.text_input("Full Name", value=chosen["full_name"])
                    e_city = st.text_input("City", value=chosen.get("city") or "")
                with ec2:
                    cats = ["health", "term", "motor", "multiple"]
                    cur = chosen.get("preferred_category") or "health"
                    e_cat = st.selectbox("Category", cats, index=cats.index(cur) if cur in cats else 0)
                    e_age = st.number_input("Age", 18, 100, value=int(chosen["age"]) if chosen.get("age") else 30)
                with ec3:
                    e_budget = st.number_input(
                        "Annual Budget (INR)",
                        min_value=0.0,
                        value=float(chosen["annual_budget_inr"]) if chosen.get("annual_budget_inr") else 0.0,
                        step=1000.0,
                    )
                    e_cov = st.number_input(
                        "Desired Coverage (INR)",
                        min_value=0.0,
                        value=float(chosen["desired_coverage_inr"]) if chosen.get("desired_coverage_inr") else 0.0,
                        step=100000.0,
                    )
                e_notes = st.text_area("Notes", value=chosen.get("notes") or "")
                if st.form_submit_button("Update Record"):
                    client.update_customer(
                        chosen["id"],
                        {
                            "full_name": e_name,
                            "city": e_city or None,
                            "age": int(e_age),
                            "preferred_category": e_cat,
                            "annual_budget_inr": float(e_budget) if e_budget > 0 else None,
                            "desired_coverage_inr": float(e_cov) if e_cov > 0 else None,
                            "notes": e_notes or None,
                        },
                    )
                    st.success("Updated.")
                    st.rerun()

        with tab_notes:
            for item in chosen.get("memory_items") or []:
                mc1, mc2, mc3 = st.columns([1.2, 2.5, 0.7])
                with mc1:
                    st.markdown(f"**`{item['memory_key']}`**")
                with mc2:
                    st.write(item["memory_value"])
                with mc3:
                    if st.button("Delete", key=f"del_{item['id']}"):
                        client.delete_memory(chosen["id"], item["id"])
                        st.rerun()

            with st.form(f"note_{chosen['id']}"):
                nc1, nc2 = st.columns([1, 2])
                with nc1:
                    nk = st.text_input("Key", placeholder="e.g. preferred_rider")
                with nc2:
                    nv = st.text_input("Value", placeholder="e.g. Critical Illness")
                if st.form_submit_button("Save Note"):
                    try:
                        client.add_memory(chosen["id"], {"memory_key": nk, "memory_value": nv})
                        st.success("Note saved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


# ---------------------------------------------------------------------------
# 6. Follow-up Drafts
# ---------------------------------------------------------------------------
elif page == "Follow-up Drafts":
    st.title("Follow-up Drafts & Approval")
    st.caption("Generate, edit, approve, or reject follow-up messages. Nothing is ever sent automatically.")

    customers = client.list_customers()
    cust_map = {c["full_name"]: c["id"] for c in customers}
    with st.expander("Generate New Follow-up Draft"):
        with st.form("gen_draft"):
            g_cust = st.selectbox("Customer", ["General"] + list(cust_map.keys()))
            g_topic = st.text_input("Topic / Context", value="10 lakh health insurance follow-up")
            g_channel = st.selectbox("Channel", ["email", "whatsapp"])
            if st.form_submit_button("Generate Draft"):
                prompt = f"Draft a {g_channel} follow-up message about {g_topic}."
                client.send_chat(prompt, customer_id=cust_map.get(g_cust))
                st.success("Draft added to the review queue below.")
                st.rerun()

    status_filter = st.selectbox("Filter Status", ["pending", "all", "approved", "edited_and_approved", "rejected"])
    items = client.list_approvals(status_filter=status_filter)

    if not items:
        st.info(f"No drafts found with status `{status_filter}`.")
    else:
        for req in items:
            with st.expander(f"{req['title']}  —  [{req['status'].upper()}]", expanded=(req["status"] == "pending")):
                st.caption(req["agent_reasoning_summary"])
                edited = st.text_area(
                    "Draft Message",
                    value=req.get("edited_content") or req["draft_content"],
                    height=150,
                    key=f"txt_{req['id']}",
                    disabled=(req["status"] != "pending"),
                )
                comments = st.text_input(
                    "Reviewer Comment",
                    value=req.get("reviewer_comments") or "",
                    key=f"cmt_{req['id']}",
                    disabled=(req["status"] != "pending"),
                )
                if req["status"] == "pending":
                    b1, b2, b3 = st.columns(3)
                    with b1:
                        if st.button("Approve", key=f"ok_{req['id']}", type="primary", use_container_width=True):
                            client.act_on_approval(req["id"], "approve", "Relationship Manager", comments)
                            st.success("Approved (ready for manual sending).")
                            st.rerun()
                    with b2:
                        if st.button("Save Edit & Approve", key=f"ed_{req['id']}", use_container_width=True):
                            client.act_on_approval(req["id"], "edit_and_approve", "Relationship Manager", comments, edited)
                            st.success("Edited and approved.")
                            st.rerun()
                    with b3:
                        if st.button("Reject", key=f"no_{req['id']}", use_container_width=True):
                            client.act_on_approval(req["id"], "reject", "Relationship Manager", comments)
                            st.warning("Rejected.")
                            st.rerun()
                else:
                    st.caption(f"Reviewed by {req.get('reviewed_by')} at {req.get('reviewed_at')}")

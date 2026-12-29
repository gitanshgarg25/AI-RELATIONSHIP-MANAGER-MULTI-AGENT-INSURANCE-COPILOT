"""Minimal B2B SaaS Streamlit interface for AI Relationship Manager – Multi-Agent Insurance Copilot."""

import pandas as pd
import streamlit as st
from api_client import BackendClient

st.set_page_config(
    page_title="AI Relationship Manager — Insurance Copilot",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle B2B SaaS styling (light background, crisp cards, neutral borders)
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; max-width: 1320px; }
    [data-testid="stSidebar"] { background-color: #FFFFFF; border-right: 1px solid #E2E8F0; }
    .metric-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
        padding: 1rem 1.15rem; margin-bottom: 0.5rem;
    }
    .metric-label { color: #64748B; font-size: 0.78rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
    .metric-value { color: #0F172A; font-size: 1.75rem; font-weight: 700; margin-top: 0.25rem; }
    .badge {
        display: inline-block; padding: 0.18rem 0.55rem; border-radius: 999px;
        font-size: 0.72rem; font-weight: 600; margin-right: 0.3rem;
    }
    .badge-demo { background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; }
    .badge-live { background: #DCFCE7; color: #166534; border: 1px solid #BBF7D0; }
    .badge-info { background: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE; }
    .badge-warn { background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA; }
    .subtle-note {
        background: #F1F5F9; border: 1px solid #E2E8F0; border-radius: 8px;
        padding: 0.65rem 0.9rem; color: #334155; font-size: 0.85rem; margin-bottom: 1rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def get_client() -> BackendClient:
    return BackendClient()


def kpi_card(label: str, value: str) -> None:
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div></div>',
        unsafe_allow_html=True,
    )


def check_backend(client: BackendClient):
    try:
        return client.health()
    except Exception as exc:
        st.error(
            f"Cannot connect to FastAPI backend at `{client.base_url}`. "
            f"Start the backend with `uvicorn app.main:app --reload`.\n\nDetails: {exc}"
        )
        st.stop()


# ---------------------------------------------------------------------------
# Sidebar Navigation
# ---------------------------------------------------------------------------
client = get_client()
health = check_backend(client)
is_demo = health.get("llm_mode", "demonstration") == "demonstration"

with st.sidebar:
    st.markdown("### Insurance Copilot")
    st.caption("Multi-Agent Relationship Manager")
    mode_badge = (
        '<span class="badge badge-demo">DEMONSTRATION MODE</span>'
        if is_demo
        else f'<span class="badge badge-live">{health.get("llm_mode").upper()}</span>'
    )
    st.markdown(mode_badge, unsafe_allow_html=True)
    st.divider()

    page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "AI Copilot",
            "Customer Profiles",
            "Policy Knowledge Base",
            "Product Comparison",
            "Human Review Centre",
            "Evaluation Centre",
        ],
        label_visibility="collapsed",
    )

    st.divider()
    st.caption(
        f"Vector DB: `{health.get('vector_store_backend')}`  \n"
        f"Embeddings: `{health.get('embedding_provider')}`"
    )
    st.caption(
        "All products, policy PDFs, and customer profiles are fictional demonstration data. "
        "No integration with InsuranceDekho systems."
    )


# ---------------------------------------------------------------------------
# Page 1: Dashboard
# ---------------------------------------------------------------------------
if page == "Dashboard":
    st.title("Operations Dashboard")
    st.markdown(
        '<div class="subtle-note"><strong>Notice:</strong> Portfolio demonstration using synthetic '
        "insurance data. "
        + (
            "Running in <strong>Demonstration Mode</strong> (no live LLM API key configured — "
            "LangGraph multi-agent orchestration, ChromaDB RAG, SQLAlchemy persistence, tool calling, "
            "and guardrails all execute live)."
            if is_demo
            else f"Connected to live LLM provider: <strong>{health.get('llm_mode')}</strong>."
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    data = client.get_dashboard()
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        kpi_card("Customer Profiles", str(data["total_customers"]))
    with c2:
        kpi_card("Conversations", str(data["total_conversations"]))
    with c3:
        kpi_card("Pending Approvals", str(data["pending_approvals"]))
    with c4:
        kpi_card("Documents Indexed", str(data["documents_indexed"]))
    with c5:
        latest_eval = data.get("latest_evaluation")
        eval_val = (
            f"{latest_eval['passed_cases']}/{latest_eval['total_cases']}"
            if latest_eval
            else "Not run"
        )
        kpi_card("Latest Eval Score", eval_val)

    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Recent Human Review Queue")
        recent = data.get("recent_approvals") or []
        if recent:
            st.dataframe(
                pd.DataFrame(recent)[["title", "request_type", "priority", "status", "created_at"]],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No approval requests yet.")

    with right:
        st.subheader("Latest Automated Evaluation")
        if latest_eval:
            st.caption(
                f"Type: `{latest_eval['evaluation_type']}` | Mode: `{latest_eval['llm_mode']}`"
            )
            metrics_df = pd.DataFrame(
                [
                    {"Metric": k.replace("_", " ").title(), "Score": f"{v:.1%}"}
                    for k, v in latest_eval["metrics"].items()
                ]
            )
            st.dataframe(metrics_df, use_container_width=True, hide_index=True)
        else:
            st.info("Run the 36-case evaluation suite in the **Evaluation Centre** to record metrics.")


# ---------------------------------------------------------------------------
# Page 2: AI Copilot
# ---------------------------------------------------------------------------
elif page == "AI Copilot":
    st.title("AI Copilot")
    st.caption(
        "6-agent LangGraph workflow: Supervisor → Customer Understanding → Policy Research / "
        "Product Comparison / Sales Assistance → Compliance & Guardrail → Supervisor Finalize."
    )

    customers = client.list_customers()
    cust_options = {"None (anonymous session)": None}
    for c in customers:
        cust_options[f"{c['full_name']} ({c.get('preferred_category') or 'general'})"] = c["id"]

    col_a, col_b, col_c, col_d = st.columns([1.6, 1, 1, 0.7])
    with col_a:
        selected_cust_label = st.selectbox("Link Customer Profile", list(cust_options.keys()))
        selected_cust_id = cust_options[selected_cust_label]
    with col_b:
        channel_mode = st.selectbox("Channel Mode", ["rm_copilot", "customer"])
    with col_c:
        save_consent = st.checkbox("Customer Memory Consent", value=True)
    with col_d:
        st.write("")
        if st.button("New Session", use_container_width=True):
            st.session_state["chat_conversation_id"] = None
            st.session_state["chat_history"] = []
            st.rerun()

    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []
    if "chat_conversation_id" not in st.session_state:
        st.session_state["chat_conversation_id"] = None

    # Quick example prompts
    st.caption("Quick prompts:")
    ex_cols = st.columns(4)
    quick_prompts = [
        ("PED Waiting Period", "What is the pre-existing disease waiting period in DemoCare Shield Plus?"),
        ("Compare Health Plans", "Compare DemoCare Shield Plus vs DemoBharat Care Essential."),
        ("Policy Contradiction", "Is the pre-existing disease waiting period 24 months or 36 months across health policies?"),
        ("Draft Follow-up", "Draft a follow-up email for a 32 year old non-smoker in Bengaluru looking for 10 lakh health cover for family of 3 under budget 30000."),
    ]
    triggered_prompt = None
    for col, (label, prompt_text) in zip(ex_cols, quick_prompts):
        with col:
            if st.button(label, use_container_width=True):
                triggered_prompt = prompt_text

    # Render history
    for entry in st.session_state["chat_history"]:
        with st.chat_message(entry["role"]):
            st.markdown(entry["content"])
            if entry["role"] == "assistant" and entry.get("meta"):
                meta = entry["meta"]
                badges = [f'<span class="badge badge-info">Intent: {meta.get("intent")}</span>']
                badges.append(
                    f'<span class="badge badge-demo">Mode: {meta.get("mode")}</span>'
                    if "demonstration" in str(meta.get("mode"))
                    else f'<span class="badge badge-live">Mode: {meta.get("mode")}</span>'
                )
                if meta.get("requires_human_approval"):
                    badges.append('<span class="badge badge-warn">HUMAN APPROVAL QUEUED</span>')
                st.markdown(" ".join(badges), unsafe_allow_html=True)

                if meta.get("comparison_table"):
                    st.dataframe(
                        pd.DataFrame(meta["comparison_table"]),
                        use_container_width=True,
                        hide_index=True,
                    )

                with st.expander("Agent Trace, Citations, Tools & Guardrails", expanded=False):
                    t1, t2, t3, t4 = st.tabs(["Agent Workflow", "Citations", "Tool Calls", "Guardrails"])
                    with t1:
                        for step in meta.get("agent_trace") or []:
                            st.markdown(
                                f"- **{step.get('agent')}** (`{step.get('status')}`): {step.get('summary')}"
                            )
                    with t2:
                        cits = meta.get("citations") or []
                        if cits:
                            for cit in cits:
                                st.markdown(
                                    f"**{cit['document_name']}** — p.{cit['page']} | *{cit['section']}* "
                                    f"(score: `{cit['score']:.3f}`)\n> {cit['passage'][:400]}"
                                )
                        else:
                            st.caption("No supporting document passages cited for this turn.")
                    with t3:
                        st.json(meta.get("tool_calls") or [])
                    with t4:
                        st.json(meta.get("guardrail_report") or {})

    user_input = st.chat_input("Ask about policies, compare products, estimate premiums, or draft a follow-up...")
    active_prompt = triggered_prompt or user_input
    if active_prompt:
        st.session_state["chat_history"].append({"role": "user", "content": active_prompt})
        with st.spinner("Running LangGraph multi-agent workflow..."):
            resp = client.send_chat(
                message=active_prompt,
                conversation_id=st.session_state["chat_conversation_id"],
                customer_id=selected_cust_id,
                channel_mode=channel_mode,
                save_memory_consent=save_consent,
            )
        st.session_state["chat_conversation_id"] = resp["conversation_id"]
        st.session_state["chat_history"].append(
            {"role": "assistant", "content": resp["response"], "meta": resp}
        )
        st.rerun()


# ---------------------------------------------------------------------------
# Page 3: Customer Profiles
# ---------------------------------------------------------------------------
elif page == "Customer Profiles":
    st.title("Customer Profiles & Long-Term Memory")
    st.caption("All profiles are synthetic demonstration records. Sensitive credentials/IDs are blocked from memory.")

    with st.expander("Create New Synthetic Customer"):
        with st.form("create_customer_form"):
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                new_name = st.text_input("Full Name *")
                new_email = st.text_input("Email (optional)")
            with fc2:
                new_age = st.number_input("Age", min_value=18, max_value=100, value=30)
                new_city = st.text_input("City", value="Bengaluru")
            with fc3:
                new_cat = st.selectbox("Preferred Category", ["health", "term", "motor", "multiple"])
                new_budget = st.number_input("Annual Budget (INR)", min_value=1000, value=25000, step=1000)
            new_consent = st.checkbox("Consent to store non-sensitive memory", value=True)
            if st.form_submit_button("Create Customer"):
                if not new_name.strip():
                    st.warning("Full name is required.")
                else:
                    client.create_customer(
                        {
                            "full_name": new_name.strip(),
                            "email": new_email.strip() or None,
                            "age": int(new_age),
                            "city": new_city.strip() or None,
                            "preferred_category": new_cat,
                            "annual_budget_inr": float(new_budget),
                            "consent_to_store_memory": new_consent,
                        }
                    )
                    st.success("Customer created.")
                    st.rerun()

    customers = client.list_customers()
    if not customers:
        st.info("No customers found.")
    else:
        cust_map = {f"{c['full_name']} [{c['id'][:10]}]": c for c in customers}
        chosen_label = st.selectbox("Select Customer", list(cust_map.keys()))
        cust = cust_map[chosen_label]

        tab_profile, tab_memory, tab_convos = st.tabs(
            ["Profile Details", "Saved Long-Term Memory", "Conversation History"]
        )

        with tab_profile:
            with st.form(f"edit_cust_{cust['id']}"):
                ec1, ec2, ec3 = st.columns(3)
                with ec1:
                    e_name = st.text_input("Full Name", value=cust["full_name"])
                    e_city = st.text_input("City", value=cust.get("city") or "")
                    e_age = st.number_input(
                        "Age (18-100)", min_value=18, max_value=100, value=int(cust["age"]) if cust.get("age") else 30
                    )
                    set_age = st.checkbox("Store Age", value=cust.get("age") is not None)
                with ec2:
                    cats = ["health", "term", "motor", "multiple"]
                    cur_cat = cust.get("preferred_category") or "health"
                    e_cat = st.selectbox("Category", cats, index=cats.index(cur_cat) if cur_cat in cats else 0)
                    e_budget = st.number_input(
                        "Annual Budget (INR)",
                        min_value=0.0,
                        value=float(cust["annual_budget_inr"]) if cust.get("annual_budget_inr") else 0.0,
                        step=1000.0,
                    )
                    e_cov = st.number_input(
                        "Desired Coverage (INR)",
                        min_value=0.0,
                        value=float(cust["desired_coverage_inr"]) if cust.get("desired_coverage_inr") else 0.0,
                        step=100000.0,
                    )
                with ec3:
                    e_fam = st.number_input(
                        "Family Size", min_value=1, max_value=15, value=int(cust["family_size"]) if cust.get("family_size") else 1
                    )
                    e_consent = st.checkbox("Memory Storage Consent", value=bool(cust.get("consent_to_store_memory")))
                    e_notes = st.text_area("RM Notes", value=cust.get("notes") or "")

                if st.form_submit_button("Save Profile Changes"):
                    payload = {
                        "full_name": e_name,
                        "city": e_city or None,
                        "age": int(e_age) if set_age else None,
                        "preferred_category": e_cat,
                        "annual_budget_inr": float(e_budget) if e_budget > 0 else None,
                        "desired_coverage_inr": float(e_cov) if e_cov > 0 else None,
                        "family_size": int(e_fam),
                        "consent_to_store_memory": e_consent,
                        "notes": e_notes or None,
                    }
                    client.update_customer(cust["id"], payload)
                    st.success("Profile updated.")
                    st.rerun()

        with tab_memory:
            st.markdown("Approved long-term facts retrieved automatically in future sessions.")
            memories = cust.get("memory_items") or []
            if memories:
                for m in memories:
                    mc1, mc2, mc3 = st.columns([1.4, 2.2, 0.8])
                    with mc1:
                        st.markdown(f"**`{m['memory_key']}`**  \n*{m['category']} · {m['source']}*")
                    with mc2:
                        st.write(m["memory_value"])
                        st.caption(f"Updated: {m['updated_at'][:19]}")
                    with mc3:
                        if st.button("Delete", key=f"del_mem_{m['id']}"):
                            client.delete_memory(cust["id"], m["id"])
                            st.rerun()
            else:
                st.info("No saved long-term memory entries for this customer.")

            st.divider()
            with st.form(f"add_mem_{cust['id']}"):
                am1, am2, am3 = st.columns([1, 2, 1])
                with am1:
                    mk = st.text_input("Memory Key", placeholder="e.g. preferred_rider")
                with am2:
                    mv = st.text_input("Memory Value", placeholder="e.g. Critical Illness Rider")
                with am3:
                    mc = st.selectbox("Category", ["preference", "underwriting_note", "asset", "follow_up"])
                if st.form_submit_button("Add / Update Memory"):
                    try:
                        client.add_memory(
                            cust["id"],
                            {"memory_key": mk, "memory_value": mv, "category": mc, "source": "rm_ui"},
                        )
                        st.success("Memory item saved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with tab_convos:
            convos = client.list_conversations(customer_id=cust["id"])
            if not convos:
                st.info("No conversations linked to this customer yet.")
            else:
                for cv in convos:
                    with st.expander(f"{cv['title']} ({cv['updated_at'][:16]})"):
                        detail = client.get_conversation(cv["id"])
                        for msg in detail.get("messages") or []:
                            st.markdown(f"**{msg['role'].title()}:** {msg['content']}")


# ---------------------------------------------------------------------------
# Page 4: Policy Knowledge Base
# ---------------------------------------------------------------------------
elif page == "Policy Knowledge Base":
    st.title("Policy Knowledge Base (RAG)")
    st.caption(
        "Upload PDF or TXT policy documents (max 10 MB). Documents are validated, chunked, "
        "embedded, and indexed into the vector store for cited retrieval."
    )

    col_up, col_search = st.columns([1, 1.2])
    with col_up:
        st.subheader("Upload & Index Document")
        with st.form("upload_doc_form"):
            up_file = st.file_uploader("Choose PDF or TXT file", type=["pdf", "txt"])
            up_title = st.text_input("Document Title (optional)")
            up_cat = st.selectbox("Category", ["health", "term", "motor", "general"])
            if st.form_submit_button("Index Document"):
                if not up_file:
                    st.warning("Please select a file first.")
                else:
                    try:
                        with st.spinner("Extracting, chunking & indexing..."):
                            rec = client.upload_document(
                                up_file.name, up_file.getvalue(), up_title, up_cat
                            )
                        st.success(f"Indexed `{rec['filename']}` ({rec['chunk_count']} chunks, {rec['page_count']} pages).")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with col_search:
        st.subheader("Semantic Policy Search")
        sq = st.text_input("Search query", placeholder="e.g. room rent limit or suicide clause")
        sc1, sc2 = st.columns([1, 1])
        with sc1:
            s_cat = st.selectbox("Filter Category", ["all", "health", "term", "motor", "general"])
        with sc2:
            s_k = st.slider("Top-K Passages", 1, 8, 4)
        if st.button("Search Knowledge Base", use_container_width=True) and sq.strip():
            hits = client.search_documents(sq.strip(), top_k=s_k, category=s_cat)
            if not hits:
                st.warning("No matching passages found above similarity threshold.")
            for h in hits:
                st.markdown(
                    f"**{h['title']}** (`{h['document_name']}`, p.{h['page']}, *{h['section']}*) — "
                    f"Relevance: `{h['score']:.3f}`"
                )
                st.info(h["passage"])

    st.divider()
    st.subheader("Indexed Documents")
    docs = client.list_documents()
    if docs:
        st.dataframe(
            pd.DataFrame(docs)[
                ["filename", "title", "category", "file_type", "page_count", "chunk_count", "embedding_provider", "is_synthetic", "indexed_at"]
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No documents indexed yet.")


# ---------------------------------------------------------------------------
# Page 5: Product Comparison
# ---------------------------------------------------------------------------
elif page == "Product Comparison":
    st.title("Product Comparison & Demo Estimator")
    st.caption("Structured comparison strictly from the synthetic database catalog. Missing attributes are never fabricated.")

    products = client.list_products()
    prod_map = {f"{p['name']} ({p['category'].title()})": p for p in products}
    selected_labels = st.multiselect(
        "Select 2 to 5 products to compare",
        list(prod_map.keys()),
        default=list(prod_map.keys())[:2] if len(prod_map) >= 2 else [],
        max_selections=5,
    )

    if len(selected_labels) >= 2:
        selected_ids = [prod_map[lbl]["id"] for lbl in selected_labels]
        cmp = client.compare_products(selected_ids)
        st.markdown(f'<div class="subtle-note">{cmp["notice"]}</div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(cmp["comparison_table"]), use_container_width=True, hide_index=True)

        if cmp.get("missing_information"):
            st.warning(
                "Missing attributes explicitly flagged (not fabricated): "
                + "; ".join(f"**{k}**: {', '.join(v)}" for k, v in cmp["missing_information"].items())
            )

        with st.expander("Key Differences Summary"):
            for d in cmp.get("differences") or []:
                st.markdown(f"- {d}")
    else:
        st.info("Select at least 2 products to generate a comparison table.")

    st.divider()
    st.subheader("Illustrative Premium Estimate Calculator (Demo Formula Only)")
    est_label = st.selectbox("Product", list(prod_map.keys()), key="est_prod")
    est_prod = prod_map[est_label]
    pe1, pe2, pe3, pe4 = st.columns(4)
    with pe1:
        est_age = st.number_input("Age", 18, 80, 32)
    with pe2:
        default_si = 10000000 if est_prod["category"] == "term" else 1000000
        est_si = st.number_input("Sum Insured / IDV (INR)", 100000, 50000000, default_si, step=100000)
    with pe3:
        est_fam = st.number_input("Family Size", 1, 10, 1)
    with pe4:
        est_tier = st.selectbox("City Tier", ["tier1", "tier2", "tier3"])
    est_smoker = st.checkbox("Smoker (health/term formula)")
    v_age = st.number_input("Vehicle Age (yrs, motor only)", 0, 20, 2) if est_prod["category"] == "motor" else None

    if st.button("Calculate Demo Estimate"):
        try:
            res = client.estimate_premium(
                {
                    "product_id": est_prod["id"],
                    "age": int(est_age),
                    "sum_insured_inr": float(est_si),
                    "family_size": int(est_fam),
                    "smoker": bool(est_smoker),
                    "city_tier": est_tier,
                    "vehicle_age_years": int(v_age) if v_age is not None else None,
                    "vehicle_idv_inr": float(est_si) if est_prod["category"] == "motor" else None,
                }
            )
            st.success(
                f"Estimated Annual Premium: **INR {res['estimated_annual_premium_inr']:,.0f}** "
                f"(~INR {res['estimated_monthly_inr']:,.0f}/month)"
            )
            st.caption(f"Formula: `{res['formula_used']}`")
            st.caption(res["disclaimer"])
        except Exception as exc:
            st.error(str(exc))


# ---------------------------------------------------------------------------
# Page 6: Human Review Centre
# ---------------------------------------------------------------------------
elif page == "Human Review Centre":
    st.title("Human Review Centre")
    st.caption(
        "No customer message or binding recommendation is ever sent automatically. "
        "Review reasoning, supporting evidence, edit drafts, and approve or reject."
    )

    filter_status = st.selectbox(
        "Filter by Status", ["pending", "all", "approved", "edited_and_approved", "rejected"]
    )
    approvals = client.list_approvals(status_filter=filter_status)

    if not approvals:
        st.info(f"No approval requests found for filter `{filter_status}`.")
    else:
        for req in approvals:
            badge_cls = "badge-warn" if req["priority"] == "high" else "badge-info"
            header = f"{req['title']}  —  [{req['status'].upper()}]  ({req['priority'].upper()} priority)"
            with st.expander(header, expanded=(req["status"] == "pending")):
                st.markdown(
                    f'<span class="badge {badge_cls}">{req["request_type"]}</span>'
                    f'<span class="badge badge-demo">Status: {req["status"]}</span>',
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Agent Reasoning Summary:** {req['agent_reasoning_summary']}")
                if req.get("guardrail_flags"):
                    st.caption(f"Guardrail Flags: `{', '.join(req['guardrail_flags'])}`")

                if req.get("supporting_evidence"):
                    with st.container(border=True):
                        st.markdown("**Supporting Evidence**")
                        for ev in req["supporting_evidence"]:
                            st.caption(
                                f"`{ev.get('document_name', 'doc')}` p.{ev.get('page', '?')} — "
                                f"{str(ev.get('passage', ''))[:260]}"
                            )

                edited_text = st.text_area(
                    "Draft Content (editable before approval)",
                    value=req.get("edited_content") or req["draft_content"],
                    height=150,
                    key=f"draft_{req['id']}",
                    disabled=(req["status"] != "pending"),
                )
                comments = st.text_input(
                    "Reviewer Comments",
                    value=req.get("reviewer_comments") or "",
                    key=f"comment_{req['id']}",
                    disabled=(req["status"] != "pending"),
                )
                reviewer = st.text_input(
                    "Reviewed By",
                    value=req.get("reviewed_by") or "Relationship Manager",
                    key=f"rev_{req['id']}",
                    disabled=(req["status"] != "pending"),
                )

                if req["status"] == "pending":
                    bc1, bc2, bc3 = st.columns(3)
                    with bc1:
                        if st.button("Approve", key=f"app_{req['id']}", type="primary", use_container_width=True):
                            client.act_on_approval(req["id"], "approve", reviewer, comments)
                            st.success("Approved (marked ready for manual send).")
                            st.rerun()
                    with bc2:
                        if st.button("Edit & Approve", key=f"edapp_{req['id']}", use_container_width=True):
                            client.act_on_approval(req["id"], "edit_and_approve", reviewer, comments, edited_text)
                            st.success("Edited draft approved.")
                            st.rerun()
                    with bc3:
                        if st.button("Reject", key=f"rej_{req['id']}", use_container_width=True):
                            client.act_on_approval(req["id"], "reject", reviewer, comments)
                            st.warning("Request rejected.")
                            st.rerun()
                else:
                    st.caption(f"Reviewed by `{req.get('reviewed_by')}` at `{req.get('reviewed_at')}`")

    st.divider()
    st.subheader("Generated Follow-Up Drafts")
    drafts = client.list_drafts()
    if drafts:
        st.dataframe(
            pd.DataFrame(drafts)[["subject", "channel", "status", "sent_externally", "created_at"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No follow-up drafts generated yet.")


# ---------------------------------------------------------------------------
# Page 7: Evaluation Centre
# ---------------------------------------------------------------------------
elif page == "Evaluation Centre":
    st.title("Evaluation Centre")
    st.caption(
        "Runs the 36-case automated deterministic test suite against the live LangGraph workflow, "
        "RAG store, tools, and guardrails. Automated scores are clearly distinguished from human assessment."
    )

    if st.button("Run 36-Case Evaluation Suite", type="primary"):
        with st.spinner("Executing all 36 evaluation test cases against live agents..."):
            run = client.run_evaluation()
        st.success(
            f"Evaluation complete — Passed **{run['passed_cases']} / {run['total_cases']}** "
            f"(mode: `{run['llm_mode']}`)."
        )
        st.rerun()

    runs = client.list_evaluation_runs()
    if not runs:
        st.info("No evaluation runs recorded yet. Click **Run 36-Case Evaluation Suite** above.")
    else:
        latest = runs[0]
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            kpi_card("Total Cases", str(latest["total_cases"]))
        with c2:
            kpi_card("Passed", str(latest["passed_cases"]))
        with c3:
            kpi_card("Failed", str(latest["failed_cases"]))
        with c4:
            kpi_card("End-to-End Rate", f"{latest['metrics'].get('end_to_end_task_success_rate', 0):.1%}")

        st.subheader("Metric Breakdown (Automated Deterministic)")
        st.dataframe(
            pd.DataFrame(
                [
                    {"Metric": k, "Value": f"{v:.1%}"}
                    for k, v in latest["metrics"].items()
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        if latest.get("failure_categories"):
            st.warning(f"Failure categories: {latest['failure_categories']}")

        st.subheader("Individual Test Case Results")
        show_only_failed = st.checkbox("Show only failed cases", value=False)
        cases_df = pd.DataFrame(latest["case_results"])
        if show_only_failed:
            cases_df = cases_df[cases_df["passed"] == False]  # noqa: E712
        if not cases_df.empty:
            st.dataframe(
                cases_df[
                    [
                        "case_id",
                        "category",
                        "passed",
                        "intent",
                        "citations_count",
                        "tool_success_rate",
                        "escalated",
                        "requires_human_assessment",
                        "failure_notes",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("Zero failures in this run.")

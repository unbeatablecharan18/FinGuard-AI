"""Generate an evidence report from a saved investigation, never re-run the agent."""
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether

def report_pdf(result,tx):
    buf=BytesIO(); styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Section",fontName="Helvetica-Bold",fontSize=13,leading=17,textColor=colors.HexColor("#087c70"),spaceBefore=13,spaceAfter=6))
    styles["BodyText"].leading=14
    doc=SimpleDocTemplate(buf,pagesize=A4,rightMargin=40,leftMargin=40,topMargin=52,bottomMargin=45,title="FinGuard AI - Investigation report")
    story=[]
    def p(t,style="BodyText"):story.append(Paragraph(escape(str(t)).replace("\n","<br/>"),styles[style]))
    p("FinGuard AI","Title");p("Evidence-based investigation report","Heading2")
    p(result["id"]+" | "+result["created_at"]);p("SYNTHETIC DEMONSTRATION ONLY")
    p("Transaction and outcome","Section")
    p(f'{tx["id"]} | {tx["account_id"]} to {tx["recipient_id"]} | INR {tx["amount"]:,.2f}')
    p(f'{result["risk_level"].upper()} risk | {result["risk_points"]}/100 heuristic points | {result["recommendation"].replace("_"," ")}')
    prob=result.get("model_probability")
    p(f'Synthetic-calibrated screening probability: {prob:.2%}' if prob is not None else "Calibrated probability unavailable for this report.")
    p(f'Verified: {result["verified"]} | Duration: {result["elapsed_ms"]:.1f} ms')
    p("Risk contributions","Section")
    for s in result["signals"]:p(f'{s["code"]} (+{s["weight"]} points): {s["description"]}')
    if not result["signals"]:p("No weighted contributions.")
    p("Agent activity and evidence","Section")
    for s in result["trace"]:
        p(f'{s["step"]}. {s.get("agent","Agent")} / {s["tool"]} - {s["status"]} ({s.get("duration_ms",0):.1f} ms)')
    for e in result["evidence"]:
        start=len(story)
        p(e["tool"].replace("_"," ").title(),"Heading3");p(e["summary"]);p("References: "+", ".join(e["references"]))
        story[start:]=[KeepTogether(story[start:])]
    memory=result.get("memory",{});recoveries=result.get("recoveries",[])
    if memory.get("cases"):
        p("Related reviewed case memory","Section")
        for m in memory["cases"]:p(f'{m["case_id"]} | {m["transaction_id"]} | {m["relationship"]} | feedback: {m.get("feedback") or "not recorded"}')
        p("Past case memory is contextual, never a fraud label.")
    if recoveries:
        p("Supervisor recovery","Section")
        for recovery in recoveries:p(f'Step {recovery["step"]}: {recovery["tool"]} - {recovery["reason"].replace("_"," ")}')
        p(f'Recovery attempts: {result.get("recovery_attempts",0)}; final verification: {result["verified"]}')
    network=next((e["details"] for e in result["evidence"] if e["tool"]=="network_patterns"),{})
    if "upstream_paths" in network:
        p("Multi-hop internal network","Section")
        for path in network["upstream_paths"]:p(" -> ".join([path[0]["source"]]+[edge["target"] for edge in path]))
        if not network["upstream_paths"]:p("No bounded upstream path observed.")
        p("These are chronological relationships, not proof of traced funds.")
    p("Human review","Section");p(result["review"]["review_status"].replace("_"," "));p(result["review"].get("review_note") or "No review note recorded.")
    if result.get("feedback"):
        p("Agent feedback","Section");p(result["feedback"]["category"].replace("_"," "));p(result["feedback"]["note"])
        if result["feedback"].get("requested_tool"):p("Requested check: "+result["feedback"]["requested_tool"])
    p("Limitations","Section")
    for limit in result["limitations"]:p(limit)
    def page(canvas,doc):
        w,h=A4;canvas.setFillColor(colors.HexColor("#0b655d"));canvas.rect(0,h-10,w,10,fill=1,stroke=0)
        canvas.setFont("Helvetica",9);canvas.setFillColor(colors.HexColor("#435563"));canvas.drawString(40,23,"FinGuard AI | Synthetic demonstration | No financial enforcement");canvas.drawRightString(w-40,23,str(doc.page))
    doc.build(story,onFirstPage=page,onLaterPages=page);return buf.getvalue()

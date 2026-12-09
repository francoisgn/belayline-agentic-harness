import re,sys
SP=open(sys.argv[2]).read()
comp=re.sub(r'<text[^>]*>.*?</text>','',SP,flags=re.S)
comp=re.sub(r'<rect width="1194" height="597" fill="url\(#(bg|halo)\)"/>','',comp)
comp=re.sub(r'viewBox="[^"]*"','viewBox="590 50 570 520"',comp,count=1).replace('<svg ','<svg class="compass" ',1)
INK="#10182c"; T="#1e1e1e"; K="#868e96"; G="#495057"
C=dict(person=("#f08c00","#fff3bf"),agents=("#1971c2","#a5d8ff"),repo=("#2f9e44","#b2f2bb"),checks=("#e8590c","#ffd8a8"),
       infer=("#0c8599","#c3fae8"),decide=("#6741d9","#d0bfff"),risk=("#e03131","#ffc9c9"))
N=8
chip=f'<svg width="40" height="40" viewBox="0 0 44 44"><circle cx="22" cy="22" r="19" fill="none" stroke="{INK}" stroke-width="3"/><circle cx="22" cy="22" r="9" fill="none" stroke="{INK}" stroke-width="3"/><path d="M22 6 L26 22 L22 38 L18 22 Z" fill="{INK}"/></svg>'
def white(n,kick,title,body):
    return f'<div class="s w"><div class="wk">{kick}</div><h2>{title}</h2>{body}<div class="foot">{chip}<span>Belayline</span><span class="pg">{n}/{N}</span></div></div>'
def card(kind,head,text,cls=""):
    s,f=C[kind]; return f'<div class="card {cls}" style="border-color:{s};background:{f}44"><b style="color:{s}">{head}</b><div>{text}</div></div>'

# Belayline 0.10.0, the last stop before 1.0. Usage:
#   python3 carousel.py out.html docs/assets/social-preview.svg [font-dir]
# then print out.html to PDF at 1080 x 1350 with a headless browser. font-dir: Inter woff2 files (render only).
P=[]
toc=["What we measured on 15 repositories","Where agents slip: the merge, not the loop","The merge gate, now a required check",
     "The operator keeps the last word","No review round wasted","The road to 1.0"]
P.append(f'''<div class="s n">{comp}<div class="cov"><div class="kick">Belayline 0.10.0 · free · open source · MIT</div>
<h1>The last stop<br>before 1.0:<br><em>enforced at the merge.</em></h1>
<p class="sub">We measured where coding agents slip in real projects. Not in the steps of the work: at the merge.</p>
<ol class="toc">{"".join(f"<li>{t}</li>" for t in toc)}</ol></div>
<div class="foot dark"><span>github.com/francoisgn/belayline-agentic-harness</span><span class="pg">1/{N}</span></div></div>''')
P.append(white(2,"Measured","15 repositories,<br>393 pull requests",
 '<div class="bigs"><div class="big"><span style="color:#1971c2">725</span><small>PRs merged since<br>each repo adopted it</small></div><div class="big"><span style="color:#2f9e44">393</span><small>counted: real<br>code changes</small></div></div>'
 +card("repo","Left out (332)","chores and releases, documentation only, tests only, CI only, ledger folds, dependency bots, small direct fixes")
 +card("checks","Read, never written","merged PRs, their verdict comments, commits and CI runs, through the GitHub API")
 +'<p class="note">One operator&#39;s projects: iOS apps, plugins, a monitor, a website. Most of the pull requests are written by agents.</p>'))
rows=[("Ready for review before any verdict","2 %"),("No adversarial review, on projects that run one","4 %"),
      ("Merged on a last verdict CHANGES REQUESTED","8 %"),("Merged on a stale approval (base merged in after it)","7 %"),
      ("Code commits after the last verdict","20 %")]
tab=''.join(f'<div class="bad" style="color:{C["agents"][0] if i<2 else C["risk"][0]}">{a}</div><div class="good"><b>{b}</b></div>' for i,(a,b) in enumerate(rows))
P.append(white(3,"Where it slips","The loop holds.<br>The merge leaks.",
 f'<div class="tab"><div class="th" style="color:{G}">Of 393 counted PRs</div><div class="th" style="color:{G}">Share</div>{tab}</div>'
 +'<p class="note">Agents follow the steps of the work. The gaps are at the end: a merge made on a negative or stale verdict, often by hand. Most "commits after the verdict" are nits fixed after "APPROVED, with nits".</p>'))
P.append(white(4,"Fix 1","The merge gate,<br>now a required check",
 card("checks","A status on every head","<code>merge-gate</code>: success, pending while only CI runs, failure with what is missing")
 +card("risk","Read from the integration branch","never from the PR's head: a PR cannot change the gate that judges it")
 +card("repo","What it checks","CI green on the exact head, an adversarial APPROVED naming that head, no open thread, no security label, the PR's traceability lines")
 +'<p class="note">Make it a required check of the branch, source GitHub Actions. Off with one setting.</p>'))
P.append(white(5,"Fix 2","The operator keeps<br>the last word",
 f'<div class="prompt">/merge-override &lt;sha&gt; &lt;reason&gt;</div>'
 +card("person","Always possible","the operator can merge past the gate, for the head the comment names")
 +card("decide","Always annotated","no reason, no override; the missing lines stay on record")
 +card("risk","Merged without the gate?","a merge that skipped the gate gets a comment asking for the reason; the dashboard counts it, and every override")))
P.append(white(6,"Fix 3","No review round wasted",
 card("agents","Base merged in after the approval","the approval holds when the merge brings only the base's content")
 +card("agents","Nits the reviewer asked for","commits <code>nits: …</code>, bounded in files and lines, keep an \"APPROVED, with nits\"")
 +card("repo","Human docs only: review: bypass","a README or a docs page needs no review; the gate checks the paths and the bypass is recorded on the PR")
 +card("risk","Never bypassed","anything an agent or CI reads as instructions: AGENTS.md, CLAUDE.md, skills, .github/, any case")))
P.append(white(7,"Pre 1.0","The road to 1.0",
 card("infer","Now: 0.10.0","the gate, the override and the bypass ship; the projects that use Belayline move to it")
 +card("checks","Next: measure again","the same count on the next merged PRs: merges on a negative or stale verdict should drop to zero, or carry a reason")
 +card("decide","Then: 1.0","once 0.10 has run in those projects for a while")
 +'<p class="note">Before 1.0 a minor version may still break; the CHANGELOG says what each project has to do.</p>'))
P.append(f'''<div class="s n"><div class="cov low"><div class="kick">Free · open source · MIT</div><h1 class="m">Where do your agents<br>slip?</h1>
<p class="q">“Check Belayline and take<br>what is useful for me.”</p><p class="url">github.com/francoisgn/belayline-agentic-harness</p></div>
<div class="foot dark"><span>Belayline 0.10.0</span><span class="pg">{N}/{N}</span></div></div>''')

FONT=sys.argv[3] if len(sys.argv)>3 else None
face=''.join(f"@font-face{{font-family:Inter;font-weight:{w};src:url('file://{FONT}/inter-latin-{w}-normal.woff2')}}" for w in (400,700,800)) if FONT else ''
css=f'''@page{{size:1080px 1350px;margin:0}}*{{box-sizing:border-box}}body{{margin:0;font-family:Inter,sans-serif}}
.s{{width:1080px;height:1350px;position:relative;overflow:hidden;page-break-after:always;padding:110px 80px 120px}}
.n{{background:linear-gradient(135deg,#10182c,#202c48);color:#f5f0e6}}.w{{background:#fff;color:{T}}}
.compass{{position:absolute;right:-50px;top:60px;width:420px;height:383px}}
.cov{{position:absolute;left:80px;right:80px;top:440px}}.cov.low{{top:360px}}
.kick{{font-size:30px;letter-spacing:.05em;color:#8aa0c0;margin-bottom:20px}}
h1{{font-size:72px;line-height:1.04;font-weight:800;letter-spacing:-2px;margin:0}}h1 em{{font-style:normal;color:#42d5e3}}h1.m{{font-size:64px}}
.sub{{font-size:30px;line-height:1.35;color:#dfe3ea;margin:26px 0 22px}}
.toc{{margin:0;padding-left:44px;font-size:29px;line-height:1.42;color:#f5f0e6}}.toc li::marker{{color:#e8a94e;font-weight:700}}
.q{{font-size:52px;line-height:1.2;color:#42d5e3;font-weight:700;margin:56px 0}}.url{{font-size:30px;color:#dfe3ea}}
.wk{{font-size:28px;letter-spacing:.08em;text-transform:uppercase;color:{K};margin-bottom:14px}}
h2{{font-size:58px;line-height:1.06;font-weight:800;letter-spacing:-1.4px;color:{INK};margin:0 0 34px}}
.card{{border:4px solid;border-radius:20px;padding:20px 26px;margin:0 0 20px;font-size:29px;line-height:1.32}}.card b{{font-size:33px;display:block;margin-bottom:4px}}
.prompt{{font-size:46px;font-weight:800;color:{INK};border-left:10px solid {INK};padding:6px 0 6px 28px;margin:0 0 34px;line-height:1.2}}
code{{font-size:27px;background:#f1f3f5;padding:1px 8px;border-radius:6px}}
.note{{font-size:29px;color:{G};margin-top:22px;line-height:1.35}}
.loop2{{display:grid;grid-template-columns:1fr 1fr;gap:22px 30px}}.st{{display:flex;gap:16px;align-items:flex-start}}
.st b{{font-size:31px;display:block}}.st small{{font-size:28px;color:{G};line-height:1.3;display:block}}
.num{{flex:none;width:56px;height:56px;border:4px solid;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:28px;font-weight:800}}
.tab{{display:grid;grid-template-columns:1fr 1.25fr;border-top:3px solid #dee2e6}}.th{{font-size:28px;font-weight:800;text-transform:uppercase;letter-spacing:.06em;padding:16px 10px}}
.bad,.good{{font-size:29px;line-height:1.3;padding:18px 10px;border-top:2px solid #e9ecef}}.bad{{color:{C["risk"][0]};font-weight:700}}.good{{color:{T}}}
.vend{{border:4px solid {INK};border-radius:22px;padding:22px 28px;margin-bottom:28px}}.brand{{font-size:72px;font-weight:800;color:{INK};line-height:1}}
.vname{{font-size:40px;font-weight:700;color:{INK};margin-top:8px}}.vurl{{font-size:28px;color:#1971c2;margin-top:8px}}.vnote{{font-size:28px;color:#868e96;margin-top:8px;line-height:1.3}}
.cols{{display:grid;grid-template-columns:1fr 1.1fr;gap:28px}}.cols p{{font-size:29px;line-height:1.32;margin:6px 0 18px}}
.lab{{font-size:28px;color:{K};text-transform:uppercase;letter-spacing:.06em}}
.us2{{border-left:8px solid #2f9e44;padding-left:22px}}.us2 ul{{margin:8px 0 0;padding-left:26px;font-size:29px;line-height:1.32}}.us2 li{{margin-bottom:14px}}
.bigs{{display:flex;gap:56px;margin-bottom:26px}}.big span{{display:block;font-size:120px;font-weight:800;line-height:1}}.big small{{font-size:29px;color:{G}}}
.foot{{position:absolute;left:80px;right:80px;bottom:50px;display:flex;align-items:center;gap:12px;font-size:28px;color:{INK};font-weight:700}}
.foot .pg{{margin-left:auto;font-weight:400;color:{K}}}.foot.dark{{color:#8aa0c0;font-weight:400}}'''
open(sys.argv[1],'w').write('<!doctype html><meta charset="utf-8"><style>'+face+css+'</style>'+''.join(P))

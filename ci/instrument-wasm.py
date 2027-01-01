#!/usr/bin/env python3
"""Disposable Rust/WASM substage trace for exact #665. Fixed mark labels only.
Marks are active only during ClientLog.prepare, and use browser Performance API.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1]);base="device/revisions/src/log"
def edit(rel, pairs):
 p=root/rel;s=p.read_text()
 for a,b in pairs:
  if s.count(a)!=1:raise SystemExit(f"Unexpected anchor {rel}: {a[:100]!r} ({s.count(a)})")
  s=s.replace(a,b,1)
 p.write_text(s)
def mark(label,indent=8):
 return ' '*indent+'crate::log::lab_trace::mark("weft-lab:wasm.'+label+'");'
def after(a,label,indent=8):return (a,a+'\n'+mark(label,indent))
def before(a,label,indent=8):return (a,mark(label,indent)+'\n'+a)
(root/(base+'/lab_trace.rs')).write_text('''// Fixed-label diagnostics, not part of production source.
#[cfg(target_arch = "wasm32")]
use wasm_bindgen::prelude::*;
#[cfg(target_arch = "wasm32")]
#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = performance, js_name = mark)]
    fn browser_mark(name: &str);
}
#[cfg(target_arch = "wasm32")]
thread_local! { static ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) }; }
#[cfg(target_arch = "wasm32")]
pub(super) struct Guard(bool);
#[cfg(target_arch = "wasm32")]
impl Guard {
    pub(super) fn start()->Self {
        let old=ACTIVE.replace(true);
        if !old { browser_mark("weft-lab:wasm.prepare.begin"); }
        Self(old)
    }
}
#[cfg(target_arch = "wasm32")]
impl Drop for Guard {
    fn drop(&mut self) {
        if !self.0 { browser_mark("weft-lab:wasm.prepare.end"); }
        ACTIVE.set(self.0);
    }
}
#[inline]
pub(super) fn mark(name:&str){
    #[cfg(target_arch = "wasm32")]
    ACTIVE.with(|a|if a.get(){browser_mark(name)});
    #[cfg(not(target_arch = "wasm32"))]
    let _=name;
}
''')
edit(base+".rs",[
("mod wire;","mod wire;\nmod lab_trace;"),
before("        let who = writer(seed);\n        if !(1..=MAX_SEQ)","validate.done"),
before("        if changes.migration.is_none() {\n            self.follow_lines(&mut changes, observed)?;","clock.done"),
after("        if changes.migration.is_none() {\n            self.follow_lines(&mut changes, observed)?;\n        }","follow.done"),
after("        let reading = self.reading_page(&changes, observed);","reading.done"),
before("        if let Some(authors) = changes.layout_authors {","changes.done"),
before("        let data = wire::encode(&body)?;\n        let digest = body.digest(&data)?;","body.begin"),
after("        let data = wire::encode(&body)?;","body.encoded"),
after("        let digest = body.digest(&data)?;","body.digest.done"),
before("        Save::wrap(self, ctx, &head, &data, objects, refs).map(Some)","wrap.begin"),
])
edit(base+"/web.rs",[
("    pub fn prepare(&self, reservation: &str, batch: EditSet, basis: &str) -> R<Outgoing> {","    pub fn prepare(&self, reservation: &str, batch: EditSet, basis: &str) -> R<Outgoing> {\n        let _trace = super::lab_trace::Guard::start();"),
after("        let a: Reservation = parse(reservation)?;\n        let seen = self.0.selection(basis)?;","reservation.done"),
])
edit(base+"/restore.rs",[
before("            let mut retired = None;\n            if let Some((held, original))","follow.page.begin",12),
before("            let overlay = format!(\"{page}/overlay\");","follow.held.done",12),
before("            let ordinary;\n            let (before, merged)","follow.overlay.read.done",12),
after("                let Some(old) = ink::native_changes(None, before) else {\n                    continue;\n                };","follow.old.native.done",16),
after("                let Some(edit) = ink::native_changes(Some(before), after) else {\n                    continue;\n                };","follow.delta.done",16),
after("                let Some(merged) = ink::apply_borrowed(None, &[&old, &edit]) else {\n                    continue;\n                };","follow.apply.done",16),
before("            if let Some(adjusted) =\n                crate::overlay::reconcile_edit","follow.reconcile.begin",12),
before("        for key in batch.captured_ink.keys() {","follow.reconcile.done"),
])
edit(base+"/shapes.rs",[
before("        let old = records(before)?;\n        let mut next = records(Some(after))?;","shapes.begin"),
after("        let old = records(before)?;","shapes.old.done"),
after("        let mut next = records(Some(after))?;","shapes.new.done"),
after("        let out = Self { edits, force };\n        out.validate()?;","shapes.diff.done"),
])
edit(base+"/wire.rs",[
before("        save.signature = sign(seed, &save.origin(&scope));","origin.sign.begin"),
after("        save.signature = sign(seed, &save.origin(&scope));","origin.sign.done"),
before("        let mut body = decode::<Body>(data)?;","package.decode.begin"),
after("        let mut body = decode::<Body>(data)?;\n        if self.commitment != Vault::id(&raw) || head.digest != body.digest(data)? {\n            return Err(INVALID);\n        }","package.validate.done"),
after("        let binding = self.body_key(&scope);","package.header.done"),
before("        let b = if let Some(packed) = compact {","package.pack.done"),
before("        self.objects.extend(objects.keys().cloned());","package.encrypt.done"),
before("        self.seal = sign(seed, &self.envelope(&scope, &h, &Vault::id(&b)));","package.sign.begin"),
after("        self.seal = sign(seed, &self.envelope(&scope, &h, &Vault::id(&b)));","package.sign.done"),
after("        self.body = STANDARD.encode(b);","package.base64.done"),
])
edit("device/revisions/stream.ts",[
("            const outgoing = this.log.prepare(string({ ...a, generation: this.generation, now: Date.now(), kind }), batch, basis)",
"""            const reservation=string({ ...a, generation: this.generation, now: Date.now(), kind })
            performance.mark("weft-lab:stream.prepare.call")
            const outgoing = this.log.prepare(reservation, batch, basis)
            performance.mark("weft-lab:stream.prepare.return")""")
])
print("Instrumented exact WASM preparation path.")

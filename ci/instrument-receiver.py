#!/usr/bin/env python3
"""Add opt-in aggregate timers to a disposable, exact Weft #665 checkout.
No production changes, no per-document values or clock alignment, no edits to
logic. Existing /api/health counters collect all of these nested timings.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def edit(rel,pairs):
 p=root/rel;s=p.read_text()
 for a,b in pairs:
  if s.count(a)!=1:raise SystemExit(f"Anchor mismatch {rel}: {a[:120]!r} count={s.count(a)}")
  s=s.replace(a,b,1)
 p.write_text(s)
base="device/revisions/src/"
core_labels={
"L_PULL":"labPull","L_SNAPSHOT_HTTP":"labSnapshotHttp","L_SNAPSHOT_DECODE":"labSnapshotDecode","L_HINT":"labPullHint","L_WANT":"labPullWant",
"L_RECEIVE":"labReceive","L_AUTH":"labReceiveAuth","L_RECEIVE_PAGE":"labReceivePage","L_CONFIRM":"labPullConfirm",
"L_EXCHANGE_POST":"labExchangePost","L_WRITE":"labJournalWrite","L_RECEIPT":"labJournalReceipt","L_COMMIT":"labJournalCommit","L_DISK":"labJournalDiskCommit","L_WARM":"labJournalWarmProjection"}
src="""// Disposable diagnostic timers: no payloads and no document identifiers.
use std::{sync::atomic::{AtomicBool,AtomicU64,Ordering::Relaxed},time::Instant};
static ENABLED: AtomicBool=AtomicBool::new(false);
pub(crate) fn enable(){ENABLED.store(true,Relaxed);}
pub(crate) struct Timing{count:AtomicU64,total:AtomicU64,longest:AtomicU64}
impl Timing{
 const fn new()->Self{Self{count:AtomicU64::new(0),total:AtomicU64::new(0),longest:AtomicU64::new(0)}}
 pub(crate) fn start(&self)->Option<Sample<'_>>{ENABLED.load(Relaxed).then(||Sample(self,Instant::now()))}
 fn snapshot(&self)->serde_json::Value{serde_json::json!({"count":self.count.load(Relaxed),"totalUs":self.total.load(Relaxed),"maxUs":self.longest.load(Relaxed)})}
}
pub(crate) struct Sample<'a>(&'a Timing,Instant);
impl Drop for Sample<'_>{fn drop(&mut self){let t=self.1.elapsed().as_micros() as u64;self.0.count.fetch_add(1,Relaxed);self.0.total.fetch_add(t,Relaxed);self.0.longest.fetch_max(t,Relaxed);}}
"""
src+='\n'.join(f'pub(crate) static {key}:Timing=Timing::new();' for key in core_labels)
src+='\npub(crate) fn report()->serde_json::Map<String,serde_json::Value>{let mut m=serde_json::Map::new();\n'+''.join(f'm.insert("{label}".into(),{key}.snapshot());\n' for key,label in core_labels.items())+'m}\n'
(root/(base+"relay/lab_timing.rs")).write_text(src)
edit(base+"relay.rs",[
 ("mod agreement;","pub(crate) mod lab_timing;\n/// Opt-in synthetic lab timers.\npub fn enable_lab_timing(){lab_timing::enable();}\npub fn lab_timings()->serde_json::Map<String,serde_json::Value>{lab_timing::report()}\nmod agreement;"),
 ("        let (raw, flags) = self.response(request, limit).await?;\n        let snapshot: Snapshot", "        let wire = lab_timing::L_SNAPSHOT_HTTP.start();\n        let (raw, flags) = self.response(request, limit).await?;\n        drop(wire);\n        let _decode = lab_timing::L_SNAPSHOT_DECODE.start();\n        let snapshot: Snapshot"),
 ("        let Page { saves, more } = page;\n        if saves.is_empty()", "        let _receive = lab_timing::L_RECEIVE.start();\n        let Page { saves, more } = page;\n        if saves.is_empty()"),
 ("            verified.push(save.routed(&self.live).map_err(io::Error::other)?);","            {\n                let _auth = lab_timing::L_AUTH.start();\n                verified.push(save.routed(&self.live).map_err(io::Error::other)?);\n            }"),
 ("        disk.with(|j| j.receive_page(verified, offered.filter(|_| !more)))?;", "        let _receipt = lab_timing::L_RECEIVE_PAGE.start();\n        disk.with(|j| j.receive_page(verified, offered.filter(|_| !more)))?;"),
 ("    async fn pull(&self, disk: &mut Storage<'_>) -> io::Result<(Inventory, ResponseFlags)> {\n        let hint", "    async fn pull(&self, disk: &mut Storage<'_>) -> io::Result<(Inventory, ResponseFlags)> {\n        let _pull = lab_timing::L_PULL.start();\n        let hint_timing = lab_timing::L_HINT.start();\n        let hint"),
 ("        let mut inline = hint.is_some();\n        let (Snapshot { inventory, page }, flags) = self.snapshot(hint).await?;\n        let mut want", "        drop(hint_timing);\n        let mut inline = hint.is_some();\n        let (Snapshot { inventory, page }, flags) = self.snapshot(hint).await?;\n        let want_timing = lab_timing::L_WANT.start();\n        let mut want"),
 ("        // A concurrent local capture or generation change can invalidate\n","        drop(want_timing);\n        // A concurrent local capture or generation change can invalidate\n"),
 ("        let verified = disk.with(|j| {\n            if !log::missing(j.receipt(), &inventory.have)","        let confirm_timing = lab_timing::L_CONFIRM.start();\n        let verified = disk.with(|j| {\n            if !log::missing(j.receipt(), &inventory.have)"),
 ("        if let Err(error) = verified {\n            if disk.with(|j| {","        drop(confirm_timing);\n        if let Err(error) = verified {\n            if disk.with(|j| {"),
 ("        self.observed(verified);\n        let journal = disk.lock().map_err(|_| invalid())?;","        self.observed(verified);\n        let _post = lab_timing::L_EXCHANGE_POST.start();\n        let journal = disk.lock().map_err(|_| invalid())?;"),
])
edit(base+"journal.rs",[
 ("    fn commit_warming(&mut self, page: Option<&str>) -> io::Result<()> {","    fn commit_warming(&mut self, page: Option<&str>) -> io::Result<()> {\n        #[cfg(feature=\"relay\")]\n        let _commit = crate::relay::lab_timing::L_COMMIT.start();"),
 (".spawn_scoped(scope, move || disk.commit(vault, state))",".spawn_scoped(scope, move || {\n                        #[cfg(feature=\"relay\")]\n                        let _disk = crate::relay::lab_timing::L_DISK.start();\n                        disk.commit(vault,state)\n                    })"),
 ("                    log.warm_page_projection(page);","                    #[cfg(feature=\"relay\")]\n                    let _warm = crate::relay::lab_timing::L_WARM.start();\n                    log.warm_page_projection(page);"),
 ("            None => self.disk.commit(self.log.vault(), &self.state)?,","            None => {\n                #[cfg(feature=\"relay\")]\n                let _disk = crate::relay::lab_timing::L_DISK.start();\n                self.disk.commit(self.log.vault(), &self.state)?\n            },"),
 ("            match self.write(input, &Objects::new()) {","            let written = {\n                let _write = crate::relay::lab_timing::L_WRITE.start();\n                self.write(input, &Objects::new())\n            };\n            match written {"),
 ("    fn commit_receipt(&mut self, inventory: &Inventory, warm: Option<&str>) -> io::Result<bool> {","    fn commit_receipt(&mut self, inventory: &Inventory, warm: Option<&str>) -> io::Result<bool> {\n        #[cfg(feature=\"relay\")]\n        let _receipt = crate::relay::lab_timing::L_RECEIPT.start();"),
])
daemon="device/rmsyncd/src/"
edit(daemon+"timing.rs",[
 ("pub(crate) fn enable() {\n    ENABLED.store(true, Relaxed);","pub(crate) fn enable() {\n    weft_revisions::relay::enable_lab_timing();\n    ENABLED.store(true, Relaxed);"),
 ("                    $($label: $name.snapshot()),+\n                });","                    $($label: $name.snapshot()),+\n                });\n                if let Some(stages)=health[\"syncTimings\"].as_object_mut(){stages.extend(weft_revisions::relay::lab_timings());}"),
 ('    CAPTURE: "capture",','    CAPTURE: "capture",\n    CAPTURE_SCAN: "labCaptureScan",\n    CAPTURE_LOCK: "labCaptureLock",\n    CAPTURE_PREP: "labCapturePrep",\n    CAPTURE_JOURNAL: "labCaptureJournal",'),
])
edit(daemon+"encrypted.rs",[
 ("        let _timing = crate::timing::CAPTURE.start();\n        local.verify_document(&self.document)?;","        let _timing = crate::timing::CAPTURE.start();\n        let scan = crate::timing::CAPTURE_SCAN.start();\n        local.verify_document(&self.document)?;"),
 ("        if files == self.stamps {\n            return Ok(false);\n        }\n        let mut journal = self.journal.lock().unwrap();\n        if enrolling", "        drop(scan);\n        if files == self.stamps {\n            return Ok(false);\n        }\n        let lock = crate::timing::CAPTURE_LOCK.start();\n        let mut journal = self.journal.lock().unwrap();\n        drop(lock);\n        let prep = crate::timing::CAPTURE_PREP.start();\n        if enrolling"),
 ("        let inputs = changed_files(root, &files, &self.stamps).map(|input| {","        drop(prep);\n        let inputs = changed_files(root, &files, &self.stamps).map(|input| {"),
 ("            if let Err(error) = local.capture(&mut journal, branch, &self.document, changes, || {\n                verify(&files)\n            }) {","            let result = {\n                let _capture = crate::timing::CAPTURE_JOURNAL.start();\n                local.capture(&mut journal, branch, &self.document, changes, || {verify(&files)})\n            };\n            if let Err(error) = result {"),
])
print("Applied exact receiver trace anchors.")

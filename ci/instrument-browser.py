#!/usr/bin/env python3
"""Instrument a disposable pinned Weft checkout, not the production source.
Each unique source anchor must match; application fails closed if it drifts.
Marks are collected using the same browser clock, with no network payloads.
"""
from pathlib import Path
import json
import sys

SPECS = json.loads(r'''{"apps/web/src/lib/tldraw/controller.ts":[["private async pasteContent(input: CanvasPaste | TLTldrawExternalContent, signal?: AbortSignal): Promise<void> {","paste.begin","after"],["                : await prepareCanvasPaste(editor, input, !!notebook.sharedEditor)","paste.prepared","after"],["                    content = clipboardDrawing(editor.store, prepared.content)","clipboard.normalize.begin","before"],["                    content = clipboardDrawing(editor.store, prepared.content)","clipboard.normalize.end","after"],["            if (!input.point) this.keepPasteOnPaper(selected)","paste.placement.done","after"],["            requestAnimationFrame(() => { if (current()) this.commitSelection() })","paste.queue.frame","before"],["    private commitSelection(): void {","selection.begin","after"],["        this.editor.store._flushHistory()\n        if (!this.pending.size || [...this.pending.values()].some(edit =>","selection.history.done","between"],["    private async flushBatch(stageDraw: boolean): Promise<void> {","flush.begin","after"],["        // Keep the group's overlay and a new image in the same write, even","flush.fonts.done","before"],["        const transforms = this.projectInkTransforms(ops, inkMoves, replacements)","flush.classify.done","before"],["        const projected: string[] = []","flush.native.done","before"],["        if (this.hasDeferredText) {\n            if (this.retryTimer) clearTimeout(this.retryTimer)","flush.project.done","before"],["        const orderChanged = this.capturePaintOrder(ops, replacements, transforms, ordered)","flush.paint.order.done","after"],["            await this.applyLocal(ops, () => {","flush.apply.begin","before"],["                const accepted = this.session.currentOverlay\n                const wonByPeer = ops.some(op => {","flush.rebind.done","between"],["                if (orderChanged || this.browserOrderNeedsRefresh) {","flush.winner.done","before"],["    private async applyLocal(ops: LocalOp[], render?: () => void): Promise<void> {","apply.local.begin","after"]],"packages/sync-engine/src/offline-session.ts":[["    private async commit(ops = this.pending, photo?: Uint8Array, onApplied?: () => void) {","session.commit.begin","after"],["            saved = await this.journal.commit(parent, ops, photo)","journal.begin","before"],["            saved = await this.journal.commit(parent, ops, photo)","journal.end","after"],["            onApplied?.()","session.onApplied.done","after"],["    apply(ops: LocalOp[], onApplied?: () => void) {","session.enqueue","after"],["            for (const op of ops) this.validate(op)","session.validate.begin","before"],["            this.invalidate()\n            await this.commit(this.pending, undefined, onApplied)","session.validate.done","between"]]}''')
root = Path(sys.argv[1])
def mark(name, indent):
    return indent + 'performance.mark("weft-lab:' + name + '");'
for rel, entries in SPECS.items():
    path = root / rel
    src = path.read_text()
    for anchor, name, mode in entries:
        if src.count(anchor) != 1:
            raise SystemExit(f"Unexpected anchor {rel}: {name}")
        # Include the method's existing leading indentation when the anchor
        # starts immediately at a method declaration instead of at line start.
        line_start = src.rfind('\n',0,src.index(anchor))+1
        pos = src.index(anchor)
        # Source anchors starting with indentation are whole-line matches.
        indent = src[line_start:pos] if pos>line_start else anchor[:len(anchor)-len(anchor.lstrip())]
        if not indent.isspace(): indent=""
        if mode == "before":
            replacement=mark(name,indent)+'\n'+anchor
        elif mode == "after":
            replacement=anchor+'\n'+mark(name,indent+('    ' if anchor.rstrip().endswith('{') else ''))
        elif mode == "between":
            a,b=anchor.split('\n',1)
            replacement=a+'\n'+mark(name,indent)+'\n'+b
        else:
            raise SystemExit(f"Unknown marker policy {mode}")
        src=src.replace(anchor,replacement,1)
    if rel.endswith('/controller.ts'):
        anchor="                } else await defaultHandleExternalTldrawContent(editor, { content, ...point && { point } })"
        if src.count(anchor)!=1: raise SystemExit("Unexpected SDK insertion anchor")
        src=src.replace(anchor,"                } else {\n"+mark("sdk.insert.begin","                    ")+"\n                    await defaultHandleExternalTldrawContent(editor, { content, ...point && { point } })\n"+mark("sdk.insert.end","                    ")+"\n                }")
    path.write_text(src)

print("Opt-in browser markers inserted into exact checkout.")

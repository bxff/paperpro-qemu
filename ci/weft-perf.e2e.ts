// Copied into a clean pinned Weft checkout for the integration workflow.
// Real browser, private test relay, ARM companion and stock QEMU editor.
import { expect, type Page } from '@playwright/test'
import { spawn, execFileSync } from 'node:child_process'
import { createInterface } from 'node:readline'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { once } from 'node:events'
import { button, createLibrary, createItem, openNotebook, canvas, test } from './notebook'
import { place } from '../apps/web/src/lib/library-link'
import { RmDocument } from '../packages/rm-format/src/index'
import { RefResolver } from '../packages/sync-engine/src/refs'
import { notebookAppend } from './v3'

test.use({ serviceWorkers: 'block', trace: 'off', screenshot: 'off', video: 'off' })
const timeout = 180_000
function pens(bytes: Buffer) {
    const doc = RmDocument.parse(bytes)
    const refs = new RefResolver(doc)
    return [...doc.tree().walk()].flatMap(([id, item]) => {
        if (item.kind !== 'line') return []
        const ref=refs.toRef(id)
        if (!ref) throw Error('Line without author')
        return [{id:ref, color:item.color, tool:item.tool, width:item.thicknessScale, points:item.points}]
    })
}
async function exported(page: Page) {
    await page.getByTestId('main-menu.button').click()
    await page.getByRole('menuitem', { name:'File', exact:true }).hover()
    const download=page.waitForEvent('download')
    await page.getByText('Download .rm (reMarkable)').click()
    return readFileSync(await (await download).path())
}
function required(name: string) {
    const value=process.env[name]; if (!value) throw Error(`Missing ${name}`);return value
}
class Bridge {
    child: ReturnType<typeof spawn>
    response: {resolve:(v:any)=>void,reject:(e:Error)=>void}|undefined
    queued: any[]=[]
    ended=false
    constructor(args: string[]) {
        this.child=spawn('python3',args,{stdio:['pipe','pipe','inherit']})
        createInterface({input:this.child.stdout!}).on('line',line=>{
            try {
                const data=JSON.parse(line);if(this.response){const active=this.response;this.response=undefined;active.resolve(data)}else this.queued.push(data)
            } catch {if(this.response){this.response.reject(Error('Invalid bridge JSON'));this.response=undefined}}
        })
        this.child.on('exit',(code,signal)=>{this.ended=true;if(this.response){this.response.reject(Error(`Native bridge exited ${code??signal}`));this.response=undefined}})
        this.child.on('error',error=>{this.ended=true;if(this.response){this.response.reject(error);this.response=undefined}})
    }
    receive(ms:number) {
        if(this.queued.length)return Promise.resolve(this.queued.shift())
        if(this.ended)return Promise.reject(Error('Native bridge ended'))
        if(this.response)throw Error('Concurrent bridge requests are not supported')
        return new Promise<any>((resolve,reject)=>{
            const timer=setTimeout(()=>{this.response=undefined;reject(Error('Native QEMU bridge timed out'))},ms)
            this.response={resolve:v=>{clearTimeout(timer);resolve(v)},reject:e=>{clearTimeout(timer);reject(e)}}
        })
    }
    async request(command: object,ms=timeout) {
        this.child.stdin!.write(JSON.stringify(command)+'\n')
        const r=await this.receive(ms);if(!r.ok)throw Error(r.error??'Native action failed');return r.result
    }
    async close() {
        if(this.ended)return
        try{await this.request({op:'quit'},10_000)}catch{}
        if(this.ended)return
        const exited=once(this.child,'exit');const timer=setTimeout(()=>this.child.kill('SIGKILL'),300_000)
        try{const [code]=await exited;if(code!==0)throw Error(`Native bridge did not shut down cleanly: ${code}`)}finally{clearTimeout(timer)}
    }
}

type Counter = {count:number,totalUs:number,maxUs:number}
type CPU = {pid:number,ticksPerSecond:number,userTicks:number,systemTicks:number}
type Callback = {serial:number,guestRealtimeSeconds:number,hostArrivalMs:number}
type Status = {hostNowMs:number,callbacks:Callback[],cpu:CPU|null,signals:{guestRealtimeSeconds:number,serial:number}[],health:{syncTimings:Record<string,Counter>,reloadReceipts:number}}
const wall = () => Number(process.hrtime.bigint())/1e6
function timings(before: Status, after: Status) {
    const a = before.health, b = after.health
    if (!a.syncTimings || !b.syncTimings) throw Error('syncTimings unavailable')
    const stages: Record<string,{count:number,guestTotalMs:number}>={}
    for (const [key,last] of Object.entries(b.syncTimings)) {
        const first=a.syncTimings[key]
        if(!first || last.count<first.count || last.totalUs<first.totalUs) throw Error('timing counter reset: '+key)
        stages[key]={count:last.count-first.count,guestTotalMs:(last.totalUs-first.totalUs)/1e3}
    }
    const x=before.cpu,y=after.cpu
    const cpu=x&&y&&x.pid===y.pid&&x.ticksPerSecond===y.ticksPerSecond&&y.userTicks>=x.userTicks&&y.systemTicks>=x.systemTicks?{userMs:(y.userTicks-x.userTicks)*1000/x.ticksPerSecond,systemMs:(y.systemTicks-x.systemTicks)*1000/x.ticksPerSecond,quantizationMs:1000/x.ticksPerSecond}:null
    return {stages,cpu,reloadReceipts:b.reloadReceipts-a.reloadReceipts}
}
function median(values:number[]) {
    if(!values.length)return null
    const sorted=[...values].sort((a,b)=>a-b), i=Math.floor(sorted.length/2)
    return sorted.length%2?sorted[i]:(sorted[i-1]+sorted[i])/2
}
test('dense browser clipboard to emulated tablet documentFinished', async({page,context,baseURL})=>{
    test.setTimeout(3_600_000)
    if(!baseURL || !/^http:\/\/127\.0\.0\.1:\d+$/.test(baseURL))throw Error('Private relay required')
    const root=required('PAPERPRO_REPO'), artifacts=required('PAPERPRO_TEST_ARTIFACTS')
    mkdirSync(artifacts,{recursive:true})
    await context.grantPermissions(['clipboard-read','clipboard-write'])
    // Exact pinned generator, not hand-created synthetic text strokes:
    // 748 independent paths, same shape properties and point construction.
    const html=execFileSync('bun',['apps/web/bench/paste-selection.ts'],{encoding:'utf8',maxBuffer:16*1024*1024})
    const match=/<div data-tldraw>([\s\S]*)<\/div>\s*$/.exec(html)
    if(!match)throw Error('Unexpected pinned clipboard fixture')
    const fixture=JSON.parse(match[1]);expect(fixture.data.shapes).toHaveLength(748)
    const chunk=(start:number,count:number)=>{
        const shapes=fixture.data.shapes.slice(start,start+count)
        if(shapes.length!==count)throw Error('Fixture exhausted')
        return '<div data-tldraw>'+JSON.stringify({...fixture,data:{...fixture.data,shapes,rootShapeIds:shapes.map((s:any)=>s.id)}})+'</div>'
    }
    await createLibrary(page)
    const name='Paper Pro dense performance';await createItem(page,name);await openNotebook(page,name)
    await expect.poll(()=>!!place(new URL(page.url()).hash)?.page).toBe(true)
    const spot=place(new URL(page.url()).hash);if(!spot?.scope||!spot.page||spot.kind!=='app')throw Error('Missing native page address')
    const relative=spot.id+'/'+spot.page+'.rm'
    const prepare=async(data:string)=>{
        await page.bringToFront()
        await page.evaluate(async html=>{
            await navigator.clipboard.write([new ClipboardItem({'text/plain':new Blob(['Weft deterministic paths'],{type:'text/plain'}),'text/html':new Blob([html],{type:'text/html'})})])
        },data)
    }
    const send=async()=>page.keyboard.press('ControlOrMeta+v')
    await canvas(page).click()
    await prepare(html)
    const seed=page.waitForResponse(r=>r.ok()&&notebookAppend(r.request(),spot.scope!),{timeout})
    await send();await seed
    await button(page,'Sync').click();await expect(button(page,'Sync')).toBeEnabled({timeout})
    const initial=pens(await exported(page));expect(initial).toHaveLength(748)
    await button(page,'Close').click();await page.getByRole('link',{name:'Settings'}).click();await button(page,'Add tablet').click()
    const profile=page.waitForEvent('download');await button(page,'Save tablet profile').click()
    const profilePath=join(artifacts,'private-fixture-profile.json')
    writeFileSync(profilePath,readFileSync((await(await profile).path())!),{mode:0o600,flag:'wx'})
    const bridge=new Bridge([join(root,'ci','weft-native-bridge.py'),'--machine',required('PAPERPRO_TEST_MACHINE'),'--firmware','3.29.1.0','--relay',baseURL,'--profile',profilePath,'--binary',required('PAPERPRO_TEST_BINARY'),'--relay-proxy',required('PAPERPRO_TEST_RELAY_PROXY'),'--artifacts',join(artifacts,'guest-perf')])
    const status=()=>bridge.request({op:'perf-status',relative},180_000) as Promise<Status>
    const nativePens=async()=>{const r=await bridge.request({op:'perf-fast-page',relative},490_000);return r?pens(Buffer.from(r.base64,'base64')):[]}
    const rows:any[]=[]
    try {
        const ready=await bridge.receive(900_000);expect(ready.ready).toBe(true);expect(ready.actual_stock_editor).toBe(true)
        await expect.poll(nativePens,{timeout:900_000}).toEqual(initial)
        await bridge.request({op:'open',label:name},600_000)
        const clockBefore=wall()
        const arm=await bridge.request({op:'perf-monitor',relative},180_000)
        const clockAfter=wall()
        // Python and Node use CLOCK_MONOTONIC on the same Linux host.
        // Refuse to compare if they do not agree within the request bracket.
        expect(arm.hostNowMs).toBeGreaterThanOrEqual(clockBefore)
        expect(arm.hostNowMs).toBeLessThanOrEqual(clockAfter)
        await page.goto('/library');await openNotebook(page,name)
        // Same browser clock for keyboard, clipboard handler, and Resource Timing.
        // Host monotonic for control/observations; never subtract guest clock from this.
        await page.evaluate(()=>{
            const w=window as any
            w.weftLabEvents=[]
            w.weftLabLongTasks=[]
            if(PerformanceObserver.supportedEntryTypes.includes('longtask'))new PerformanceObserver(list=>w.weftLabLongTasks.push(...list.getEntries().map(e=>({startTime:e.startTime,duration:e.duration})))).observe({entryTypes:['longtask']})
            document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='v')w.weftLabEvents.push({kind:'keydown',ms:performance.now()})},{capture:true})
            document.addEventListener('paste',()=>w.weftLabEvents.push({kind:'paste',ms:performance.now()}),{capture:true})
        })
        const report=()=>writeFileSync(join(artifacts,'performance.json'),JSON.stringify({
            firmware:ready.firmware,weftSha256:ready.binary_sha256,source:'014f9dd2b2c3904c689807c647c2d4b37adbab07',
            workload:'748 pinned paths, 16 incremental 22-path clipboards, 748–1078 prior strokes',
            excluded:'stock editor painting and physical display response',
            instrumentation:'detailed fixed-label WASM prepare and browser timing markers in disposable #665 checkout; diagnostic, not baseline A/B',
            hostClock:'same-host monotonic key dispatch to first callback HTTP header; upper bound including monitor, shell, guest Wi-Fi; not the exact D-Bus emit time',
            guestClock:'rmsyncd Instant aggregate deltas; stages can overlap, no physical interpretation',
            rows,
            medians:{browserKeyToRequestMs:median(rows.flatMap(r=>r.browser?.keyToRequestMs==null?[]:[r.browser.keyToRequestMs])),
                hostDbusUpperMs:median(rows.map(r=>r.hostDbusUpperMs))}
        },null,2)+'\n')
        let previous=initial
        for(let i=0;i<16;i++){
            // Distinct deterministic sub-selection. Position the cursor in four
            // quadrants; never change the clipboard payload for a comparison.
            await canvas(page).click({position:{x:180+(i%2)*180,y:230+(Math.floor(i/2)%2)*180}})
            await prepare(chunk(i*22,22))
            await page.evaluate(()=>{(window as any).weftLabEvents=[];(window as any).weftLabLongTasks=[];performance.clearResourceTimings()})
            const before=await status()
            const response=page.waitForResponse(r=>r.ok()&&notebookAppend(r.request(),spot.scope!),{timeout})
            const start=wall()
            expect(before.hostNowMs).toBeLessThanOrEqual(start)
            const paste=send()
            // Block on the direct guest event callback in the Python bridge's
            // host HTTP server; no guest command or /health poll is in the loop.
            const signal=await bridge.request({op:'perf-await',count:before.callbacks.length},610_000) as Callback
            const observedAt=wall()
            await paste
            const append=await response;const url=append.url()
            const upper=signal.hostArrivalMs-start
            expect(upper).toBeGreaterThanOrEqual(0)
            expect(signal.hostArrivalMs).toBeLessThanOrEqual(observedAt)
            await append.finished()
            const observed=await status()
            const browser=await page.evaluate(url=>{
                const events=(window as any).weftLabEvents as {kind:string,ms:number}[]
                const key=events.find(e=>e.kind==='keydown'),p=events.find(e=>e.kind==='paste')
                if(!key||!p)return null
                const requests=performance.getEntriesByName(url,'resource').filter(e=>e.startTime>=key.ms) as PerformanceResourceTiming[]
                if(requests.length!==1 || requests[0].requestStart<key.ms || requests[0].responseEnd<requests[0].requestStart)return {keyToPasteMs:p.ms-key.ms,keyToRequestMs:null,keyToResponseMs:null}
                const r=requests[0]
                const longTasks=((window as any).weftLabLongTasks as {startTime:number,duration:number}[]).filter(e=>e.startTime<r.responseEnd && e.startTime+e.duration>key.ms)
                const marks=performance.getEntriesByType('mark').filter(e=>e.name.startsWith('weft-lab:')&&e.startTime>=key.ms&&e.startTime<=r.responseEnd).map(e=>({name:e.name.slice(9),offsetMs:e.startTime-key.ms}))
                return {marks,keyToPasteMs:p.ms-key.ms,keyToRequestMs:r.requestStart-key.ms,keyToResponseMs:r.responseEnd-key.ms,
                    requestToFirstByteMs:r.responseStart-r.requestStart,receiveBodyMs:r.responseEnd-r.responseStart,
                    fetchToRequestMs:r.requestStart-r.fetchStart,transferSize:r.transferSize,
                    longTasks,serverTiming:r.serverTiming.map(h=>({name:h.name,duration:h.duration}))}
            },url)
            // A missing mark is a diagnostic failure, not evidence that the step was free.
            if (!browser || !('marks' in browser)) throw Error('Browser diagnostics missing')
            for (const name of ['paste.begin','sdk.insert.begin','sdk.insert.end','flush.begin','journal.begin','stream.prepare.call','stream.prepare.return','wasm.prepare.begin','wasm.prepare.end','wasm.follow.done','wasm.package.pack.done']) {
                if (!browser.marks.some(m=>m.name===name)) throw Error('Missing browser marker: '+name)
            }
            // Verify native state after timing. UART file copies/serialization
            // and browser export must not be counted as sync latency.
            const current=pens(await exported(page));expect(current).toHaveLength(previous.length+22)
            const existing=new Map(current.map(s=>[JSON.stringify(s.id),JSON.stringify(s)]))
            for(const s of previous)expect(existing.get(JSON.stringify(s.id))).toBe(JSON.stringify(s))
            await expect.poll(nativePens,{timeout:600_000}).toEqual(current)
            const after=await status()
            expect(after.signals.length-before.signals.length).toBe(1)
            expect(after.callbacks.length-before.callbacks.length).toBe(1)
            expect(after.signals.at(-1)?.serial).toBe(signal.serial)
            expect(after.signals.at(-1)?.guestRealtimeSeconds).toBe(signal.guestRealtimeSeconds)
            expect(after.health.reloadReceipts-before.health.reloadReceipts).toBeGreaterThanOrEqual(1)
            rows.push({iteration:i+1,priorStrokes:previous.length,strokes:current.length,exactNative:true,
                browser,hostDbusUpperMs:upper,callbackToBridgeResponseMs:observedAt-signal.hostArrivalMs,
                guestSignalRealtimeSeconds:signal.guestRealtimeSeconds,matchingSignalCount:after.signals.length-before.signals.length,
                guest:timings(before,observed),guestAfterParityCheck:timings(before,after)})
            previous=current;report()
        }
        expect(rows).toHaveLength(16);expect(previous).toHaveLength(1100)
    }finally{await bridge.close()}
})

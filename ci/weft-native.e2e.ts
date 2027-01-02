// Copied into a clean pinned Weft checkout for the integration workflow.
// Real browser, private test relay, ARM companion and stock QEMU editor.
import { expect, type Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { once } from 'node:events'
import { button, createLibrary, createItem, openNotebook, addText, canvas, test } from './notebook'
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

test('stock reMarkable downloads browser ink and publishes real offline pen ink after native network reconnect',async({page,baseURL})=>{
    test.setTimeout(2_400_000)
    if(!baseURL || !/^http:\/\/127\.0\.0\.1:\d+$/.test(baseURL))throw Error('Private relay required')
    const root=required('PAPERPRO_REPO'),artifacts=required('PAPERPRO_TEST_ARTIFACTS')
    const rm1=process.env.PAPERPRO_TEST_MODEL==='remarkable-1'
    const profilePath=join(artifacts,'private-fixture-profile.json');mkdirSync(artifacts,{recursive:true})
    await createLibrary(page)
    const name='Paper Pro live scratch';await createItem(page,name);await openNotebook(page,name)
    await expect.poll(()=>!!place(new URL(page.url()).hash)?.page).toBe(true)
    const spot=place(new URL(page.url()).hash);if(!spot?.scope||!spot.page||spot.kind!=='app')throw Error('Missing native page address')
    const relative=spot.id+'/'+spot.page+'.rm'
    const save=async(text:string,second=false)=>{
        const response=page.waitForResponse(r=>r.ok()&&notebookAppend(r.request(),spot.scope!),{timeout})
        if(!second)await addText(page,text)
        else {
            // The shared helper always inserts at y=260. Put the second
            // label on a different canvas row so the visual test is not
            // comparing overlapping glyphs.
            await expect(canvas(page)).toBeVisible()
            await expect(page.locator('.wf-editor-opening').first()).toBeHidden()
            const box=(await canvas(page).boundingBox())!
            const y=Math.min(box.height-40,Math.max(330,box.height*.70))
            await page.keyboard.press('t');await page.mouse.click(box.x+box.width/2,box.y+y)
            await page.keyboard.type(text);await page.keyboard.press('Escape')
            await expect(page.locator('.tl-shape[data-shape-type=text]').filter({hasText:text}).first()).toBeVisible()
        }
        await response;await button(page,'Sync').click();await expect(button(page,'Sync')).toBeEnabled({timeout})
    }
    await save('Browser first');const first=pens(await exported(page));expect(first.length).toBeGreaterThan(0)
    await button(page,'Close').click();await page.getByRole('link',{name:'Settings'}).click();await button(page,'Add tablet').click()
    const profile=page.waitForEvent('download');await button(page,'Save tablet profile').click()
    writeFileSync(profilePath,readFileSync((await(await profile).path())!),{mode:0o600,flag:'wx'})
    const bridge=new Bridge([join(root,'ci','weft-native-bridge.py'),'--machine',required('PAPERPRO_TEST_MACHINE'),'--transport',process.env.PAPERPRO_TEST_TRANSPORT??'wifi','--model',process.env.PAPERPRO_TEST_MODEL??'remarkable-paper-pro','--firmware',process.env.PAPERPRO_TEST_FIRMWARE??'3.29.1.0','--relay',baseURL,'--profile',profilePath,'--binary',required('PAPERPRO_TEST_BINARY'),'--relay-proxy',required('PAPERPRO_TEST_RELAY_PROXY'),'--artifacts',join(artifacts,'guest'),...(process.env.PAPERPRO_TEST_STOCK_DBUS_PROBE==='1'?['--stock-dbus-probe']:[]),...(process.env.PAPERPRO_TEST_WIRE_PROBE==='1'?['--dbus-wire-probe']:[]),...(process.env.PAPERPRO_TEST_QT_WIRE_HELPER?['--qt-wire-helper',process.env.PAPERPRO_TEST_QT_WIRE_HELPER]:[])])
    const nativePens=async()=>{const r=await bridge.request({op:'page',relative});return r?pens(Buffer.from(r.base64,'base64')):[]}
    try {
        const ready=await bridge.receive(900_000);expect(ready.ready).toBe(true);expect(ready.actual_stock_editor).toBe(true)
        await expect.poll(nativePens,{timeout}).toEqual(first)
        writeFileSync(join(artifacts,'ingress-milestones.json'),JSON.stringify({firmware:ready.firmware,binarySha256:ready.binary_sha256,firstStrokes:first.length,firstExact:true},null,2)+'\n')
        const opened=await bridge.request({op:'open',label:name},600_000);expect(opened.controls).toBeGreaterThan(0)
        const baseline=rm1?null:await bridge.request({op:'baseline'})
        if(process.env.PAPERPRO_TEST_QT_WIRE_HELPER)await bridge.request({op:'qt-wire-evidence'},180_000)
        await bridge.request({op:'monitor-reload'})
        await page.goto('/library');await openNotebook(page,name);await save('Browser second',true)
        const second=pens(await exported(page));expect(second.length).toBeGreaterThan(first.length)
        await expect.poll(nativePens,{timeout}).toEqual(second)
        writeFileSync(join(artifacts,'ingress-milestones.json'),JSON.stringify({firmware:ready.firmware,binarySha256:ready.binary_sha256,firstStrokes:first.length,secondStrokes:second.length,firstExact:true,secondExact:true},null,2)+'\n')
        // Stronger evidence: sample actual panel pixels while the native
        // notebook is open, then deliberately reopen it for the separate
        // offline edit. Preserve the separate open-editor result.
        let visual=rm1?{changed_pixels:null,sha256:null,status:'not-measured'}:{changed_pixels:0,sha256:baseline.sha256}
        const visibleDeadline=Date.now()+60_000
        while(!rm1 && Date.now()<visibleDeadline && (visual.changed_pixels??0)<100) {
            visual=await bridge.request({op:'visual-diff'})
            if((visual.changed_pixels??0)<100)await new Promise(r=>setTimeout(r,2000))
        }
        if(process.env.PAPERPRO_TEST_MODEL==='remarkable-2')visual=await bridge.request({op:'visual-stable'},180_000)
        const summarize=(value:any)=>value?{count:pens(Buffer.from(value.base64,'base64')).length,sha256:value.sha256}:null
        const reload=await bridge.request({op:'reload-evidence',relative})
        const diagnostics:any={visual,baseline,reload,secondStrokes:second.length}
        const diag=()=>writeFileSync(join(artifacts,'offline-diagnostic.json'),JSON.stringify(diagnostics,null,2)+'\n')
        const beforeClose=rm1?await bridge.request({op:'page',relative}):null
        if(rm1){expect(pens(Buffer.from(beforeClose.base64,'base64'))).toEqual(second);diagnostics.beforeClose=summarize(beforeClose);diag()}
        const reopen=await bridge.request({op:'reopen',relative,label:name},900_000)
        diagnostics.reopen={closed:summarize(reopen.closed),reopened:summarize(reopen.reopened),inventory:reopen.inventory,visual:reopen.visual};diag()
        expect(pens(Buffer.from(reopen.closed.base64,'base64'))).toEqual(second)
        expect(pens(Buffer.from(reopen.reopened.base64,'base64'))).toEqual(second)
        if(rm1){expect(reopen.closed.sha256).toBe(beforeClose.sha256);expect(reopen.reopened.sha256).toBe(beforeClose.sha256)}
        await bridge.request({op:'offline'})
        const stroke=await bridge.request({op:'stroke',relative},900_000)
        diagnostics.stroke={before:summarize(stroke.before),after_draw:summarize(stroke.after_draw),after_close:summarize(stroke.after_close),inventory:stroke.inventory};diag()
        const previous=new Map(second.map(line=>[JSON.stringify(line.id),JSON.stringify(line)]))
        let attempt=0
        await expect.poll(async()=> {
            const current=await bridge.request({op:'page',relative})
            const lines=current?pens(Buffer.from(current.base64,'base64')):[]
            const survived=lines.filter(line=>previous.get(JSON.stringify(line.id))===JSON.stringify(line)).length
            diagnostics.poll={attempt:++attempt,sha256:current?.sha256,count:lines.length,priorUnchanged:survived};diag()
            return lines.length>second.length && survived===second.length
        },{timeout}).toBe(true)
        const offline=await nativePens();expect(pens(await exported(page))).toEqual(second)
        await bridge.request({op:'online'},600_000)
        await button(page,'Sync').click();await expect(button(page,'Sync')).toBeEnabled({timeout})
        await expect.poll(async()=>pens(await exported(page)),{timeout}).toEqual(offline)
        writeFileSync(join(artifacts,'summary.json'),JSON.stringify({firstStrokes:first.length,secondStrokes:second.length,offlineStrokes:offline.length,openEditorVisualChangedPixels:visual.changed_pixels,openEditorMatchesReopenedROI:reopen.visual.matches_open_roi,actualStockEditor:true,firmware:ready.firmware,binarySha256:ready.binary_sha256,transport:ready.transport,dbusProfile:ready.dbus_profile},null,2)+'\n')
        if(rm1)await bridge.request({op:'rm1-current-execute-probe'},240_000)
        else if(process.env.PAPERPRO_TEST_EXECUTE_PROBE==='1')await bridge.request({op:'legacy-execute-probe'},240_000)
        // Actual native D-Bus delivery is required independently of whether
        // this original no-Connect-account editor has a live subscriber.
        expect(reload.document_finished_count).toBe(1)
        expect(reload.exact_relative_path_count).toBe(1)
        if(process.env.PAPERPRO_TEST_WIRE_PROBE==='1'||process.env.PAPERPRO_TEST_STOCK_DBUS_PROBE==='1'){
            const actualFinished=reload.actual_weft_wire_headers?.filter((h:any)=>h.type===4&&h.member==='documentFinished')
            expect(actualFinished).toHaveLength(1)
            expect(actualFinished[0].signature).toBe('(ay)(aay)(aay)')
            if(rm1){expect(reload.candidate_owner).toMatch(/^:[0-9]+\.[0-9]+$/);expect(actualFinished[0].sender).toBe(reload.candidate_owner)}
        }
        if(process.env.PAPERPRO_TEST_REQUIRE_LIVE_PAINT==='1'){
            if(rm1)throw new Error('RM1 live repaint is not qualified by this fixture')
            expect(visual.changed_pixels).toBeGreaterThanOrEqual(100)
            expect(reopen.visual.matches_open_roi).toBe(true)
        }
    } finally {await bridge.close()}
})

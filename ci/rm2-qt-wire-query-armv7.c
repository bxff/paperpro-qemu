/*
 * Opt-in disposable stock Qt 6.8.2 ARM EABI5 diagnostic, not a production
 * extension. Uses the actual process's already loaded Qt marshalling
 * registry, not embedded XML. No registration/injection of fake types.
 * Public Qt v6.8.2 headers: qmetatype.h, qbytearrayview.h, qdbusmetatype.h.
 * On this exact ARM ABI, QByteArrayView is {32-bit length, pointer}; QMetaType
 * is one trivial pointer. Both exported functions checked in stock ELF.
 * The initializer starts one bounded waiter; it never calls Qt before an
 * explicit fixture marker after original process startup. No method hooks.
 * SPDX-License-Identifier: MIT
 */
typedef unsigned int u32;
typedef unsigned long thread_t;
typedef int ssize32;
extern int pthread_create(thread_t *, const void *, void *(*)(void *), void *);
extern int pthread_detach(thread_t);
extern unsigned sleep(unsigned);
extern int access(const char *, int);
extern int open(const char *, int, ...);
extern ssize32 write(int,const void *,u32);
extern ssize32 read(int,void *,u32);
extern int close(int);
extern char *getenv(const char *);
extern void *qt_type_from_name(u32,const char *)
    __asm__("_ZN9QMetaType8fromNameE14QByteArrayView");
extern const char *qt_wire_signature(void *)
    __asm__("_ZN13QDBusMetaType15typeToSignatureE9QMetaType");

#define MARKER "/tmp/dot-qt-wire-query-ready"
#define XOUT "/tmp/dot-qt-wire-xochitl.txt"
#define SOUT "/tmp/dot-qt-wire-rm-sync.txt"
#define O_EXCLUSIVE_PRIVATE 0xC1 /* ARM Linux O_WRONLY|O_CREAT|O_EXCL */

static u32 length(const char *s,u32 limit) {
    u32 n=0;if(!s)return 0;while(n<limit&&s[n])n++;return n;
}
static int same(const char *a,const char *b) {
    while(*a&&*a==*b){a++;b++;}return *a==*b;
}
static int send_all(int fd,const char *s,u32 n) {
    while(n){ssize32 k=write(fd,s,n);if(k<=0||(u32)k>n)return 0;s+=k;n-=(u32)k;}return 1;
}
static int text(int fd,const char *s) {
    u32 n=length(s,128);return n<128&&send_all(fd,s,n);
}
static int signature_chars(const char *s) {
    u32 n=length(s,64);if(!n||n==64)return 0;
    for(u32 i=0;i<n;i++){
        char c=s[i];if(!((c>='a'&&c<='z')||c=='('||c==')'||c=='{'||c=='}'))return 0;
    }
    return 1;
}
static const char *output_for_process(void) {
    /* The existing synthetic QML fixture launches through ld.so explicitly;
     * only its exact opt-in role is accepted. No role is set for stock probe. */
    const char *role=getenv("DOT_QT_WIRE_ROLE");
    if(role && same(role,"xochitl"))return XOUT;
    char b[24]={0};int fd=open("/proc/self/comm",0);if(fd<0)return 0;
    ssize32 n=read(fd,b,sizeof(b)-1);close(fd);
    if(n<=0||n>=(ssize32)sizeof(b))return 0;
    if(b[n-1]=='\n')b[n-1]=0;
    if(same(b,"xochitl"))return XOUT;
    if(same(b,"rm-sync"))return SOUT;
    return 0;
}
static void *query(void *unused) {
    (void)unused;
    const char *out=0;
    /* Start only on explicit marker, for at most 240 guest seconds. */
    for(unsigned i=0;i<240;i++){
        if(access(MARKER,0)==0&&(out=output_for_process()))break;
        sleep(1);
    }
    if(!out)return 0;
    int fd=open(out,O_EXCLUSIVE_PRIVATE,0600);if(fd<0)return 0;
    const char *const names[]={"QByteArray","QString","bool","dot_lab_no_such_qt_type",
        "entry::Id","entry::file::Paths","rmsync::BatchStatus","rmsync::ProgressStats","rmsync::ExecuteRequest"};
    int ok=1;
    for(unsigned i=0;i<sizeof(names)/sizeof(names[0])&&ok;i++){
        const char *name=names[i];void *type=qt_type_from_name(length(name,128),name);
        const char *sig=type?qt_wire_signature(type):0;
        const char *status=!type?"UNREGISTERED":!sig?"NO_SIGNATURE":!signature_chars(sig)?"INVALID_SIGNATURE":sig;
        ok=text(fd,name)&&text(fd,"=")&&text(fd,status)&&text(fd,"\n");
    }
    if(ok)text(fd,"END\n");
    close(fd);return 0;
}
__attribute__((constructor))
static void start_waiter(void) {
    thread_t worker;
    if(pthread_create(&worker,0,query,0)==0)(void)pthread_detach(worker);
}

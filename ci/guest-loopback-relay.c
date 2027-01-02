/* Synthetic Paper Pro guest test only. Keep Weft's localhost HTTP rule intact
 * while routing real TCP over the emulated Wi-Fi link. No external listener,
 * credentials, TLS bypass, configurable destination or protocol rewriting.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <unistd.h>
#ifndef LAB_RELAY_IP
#define LAB_RELAY_IP "10.11.98.100"
#endif
#ifndef LAB_RELAY_PORT
#define LAB_RELAY_PORT 8080
#endif
#ifndef LAB_LISTEN_PORT
#define LAB_LISTEN_PORT 8080
#endif
#define LIMIT 32
static struct timeval rd_timeout={120,0},wr_timeout={8,0};
static int remote(void) {
    int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)return -1;
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(LAB_RELAY_PORT)};
    if(inet_pton(AF_INET,LAB_RELAY_IP,&a.sin_addr)!=1)goto fail;
    int flags=fcntl(fd,F_GETFL,0);if(flags<0||fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0)goto fail;
    if(connect(fd,(struct sockaddr*)&a,sizeof(a))<0){
        if(errno!=EINPROGRESS)goto fail;
        struct pollfd p={.fd=fd,.events=POLLOUT};
        if(poll(&p,1,8000)<=0)goto fail;
        int err=0;socklen_t n=sizeof(err);
        if(getsockopt(fd,SOL_SOCKET,SO_ERROR,&err,&n)<0||err)goto fail;
    }
    if(fcntl(fd,F_SETFL,flags)<0)goto fail;
    return fd;
fail:close(fd);return -1;
}
struct pipe_pair{int from,to;};
static void *copy(void *arg){
    struct pipe_pair *p=arg;char b[16384];
    for(;;){
        ssize_t n=recv(p->from,b,sizeof(b),0);
        if(n==0){shutdown(p->to,SHUT_WR);return NULL;}
        if(n<0){if(errno==EINTR)continue;break;}
        for(ssize_t off=0;off<n;){
            ssize_t w=send(p->to,b+off,(size_t)(n-off),0);
            if(w<0&&errno==EINTR)continue;
            if(w<=0)goto stop;
            off+=w;
        }
    }
stop:shutdown(p->from,SHUT_RDWR);shutdown(p->to,SHUT_RDWR);return NULL;
}
static void serve(int client){
    int other=remote();if(other<0)_exit(1);
    int fds[2]={client,other};
    for(int i=0;i<2;i++){
        if(setsockopt(fds[i],SOL_SOCKET,SO_RCVTIMEO,&rd_timeout,sizeof(rd_timeout))<0 ||
           setsockopt(fds[i],SOL_SOCKET,SO_SNDTIMEO,&wr_timeout,sizeof(wr_timeout))<0)_exit(1);
    }
    struct pipe_pair up={client,other},down={other,client};
    pthread_t t;
    if(pthread_create(&t,NULL,copy,&up)!=0)_exit(1);
    copy(&down);pthread_join(t,NULL);close(other);close(client);_exit(0);
}
int main(void){
    signal(SIGPIPE,SIG_IGN);
    int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)return 1;
    int yes=1;setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&yes,sizeof(yes));
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(LAB_LISTEN_PORT)};
    if(inet_pton(AF_INET,"127.0.0.1",&a.sin_addr)!=1){close(fd);return 1;}
    if(bind(fd,(struct sockaddr*)&a,sizeof(a))<0||listen(fd,LIMIT)<0)return 1;
    int active=0;
    for(;;){
        while(waitpid(-1,NULL,WNOHANG)>0)active--;
        struct pollfd p={.fd=fd,.events=POLLIN};
        int ready=poll(&p,1,1000);if(ready<0&&errno==EINTR)continue;if(ready<0)return 1;if(!ready)continue;
        int client=accept(fd,NULL,NULL);if(client<0){if(errno==EINTR)continue;return 1;}
        if(active>=LIMIT){close(client);continue;}
        pid_t child=fork();if(child==0){close(fd);serve(client);}if(child>0)active++;close(client);
    }
}

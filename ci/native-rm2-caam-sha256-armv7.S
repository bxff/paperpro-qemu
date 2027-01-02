/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A tiny static Linux ARM EABI AF_ALG known-answer test. Explicitly select
 * the CAAM driver by driver name, never silently test the generic CPU hash.
 * Exit 0 iff SHA256("abc") returns the independent standard vector.
 * Nonzero exits identify failed API stage; no secret inputs or output.
 */
.syntax unified
.arch armv7-a
.arm
.global _start
.text
_start:
    mov r0, #38      /* AF_ALG */
    mov r1, #5       /* SOCK_SEQPACKET */
    mov r2, #0
    movw r7, #281    /* socket */
    svc #0
    cmp r0, #0
    blt fail_socket
    mov r4, r0
    ldr r1, =sockaddr
    mov r2, #88
    movw r7, #282    /* bind */
    svc #0
    cmp r0, #0
    bne fail_bind
    mov r0, r4
    mov r1, #0
    mov r2, #0
    movw r7, #285    /* accept */
    svc #0
    cmp r0, #0
    blt fail_accept
    mov r5, r0
    ldr r1, =abc
    mov r2, #3
    mov r7, #4
    svc #0
    cmp r0, #3
    bne fail_write
    mov r0, r5
    ldr r1, =digest
    mov r2, #32
    mov r7, #3
    svc #0
    cmp r0, #32
    bne fail_read
    ldr r1, =digest
    ldr r2, =expected
    mov r3, #32
cmp_loop:
    ldrb r0, [r1], #1
    ldrb r6, [r2], #1
    cmp r0, r6
    bne fail_digest
    subs r3, r3, #1
    bne cmp_loop
    mov r0, #0
    b exit
fail_socket: mov r0, #10; b exit
fail_bind: mov r0, #11; b exit
fail_accept: mov r0, #12; b exit
fail_write: mov r0, #13; b exit
fail_read: mov r0, #14; b exit
fail_digest: mov r0, #15
exit:
    mov r7, #1
    svc #0
.section .rodata
.balign 4
sockaddr:
    .short 38
    .asciz "hash"
    .space 9
    .long 0, 0
    .asciz "sha256-caam"
    .space 52
abc: .ascii "abc"
expected:
    .byte 0xba,0x78,0x16,0xbf,0x8f,0x01,0xcf,0xea,0x41,0x41,0x40,0xde,0x5d,0xae,0x22,0x23
    .byte 0xb0,0x03,0x61,0xa3,0x96,0x17,0x7a,0x9c,0xb4,0x10,0xff,0x61,0xf2,0x00,0x15,0xad
.bss
.balign 4
digest: .space 32
.section .note.GNU-stack,"",%progbits

/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A tiny static Linux ARM EABI AF_ALG known-answer test. Explicitly select
 * the CAAM driver by driver name, never silently test the generic CPU hash.
 * Exit 0 iff AES128 ECB decryption (FIPS 197 vector) returns the independent standard vector.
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
    mov r8, r0
    ldr r1, =sockaddr
    mov r2, #88
    movw r7, #282    /* bind */
    svc #0
    cmp r0, #0
    bne fail_bind
    mov r0, r4
    movw r1, #279 /* SOL_ALG */
    mov r2, #1 /* ALG_SET_KEY */
    ldr r3, =key
    mov r4, #16
    movw r7, #294 /* setsockopt */
    svc #0
    cmp r0, #0
    bne fail_key
    mov r0, r8
    mov r1, #0
    mov r2, #0
    movw r7, #285    /* accept */
    svc #0
    cmp r0, #0
    blt fail_accept
    mov r5, r0
    ldr r1, =msg
    mov r2, #0
    movw r7, #296 /* sendmsg */
    svc #0
    cmp r0, #16
    bne fail_write
    mov r0, r5
    ldr r1, =digest
    mov r2, #16
    mov r7, #3
    svc #0
    cmp r0, #16
    bne fail_read
    ldr r1, =digest
    ldr r2, =expected
    mov r3, #16
cmp_loop:
    ldrb r0, [r1], #1
    ldrb r6, [r2], #1
    cmp r0, r6
    bne fail_digest
    subs r3, r3, #1
    bne cmp_loop
    mov r0, #0
    b exit
fail_key: mov r0, #16; b exit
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
    .asciz "skcipher"
    .space 5
    .long 0, 0
    .asciz "ecb-aes-caam"
    .space 51
key: .byte 0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,0x08,0x09,0x0a,0x0b,0x0c,0x0d,0x0e,0x0f
cipher: .byte 0x69,0xc4,0xe0,0xd8,0x6a,0x7b,0x04,0x30,0xd8,0xcd,0xb7,0x80,0x70,0xb4,0xc5,0x5a
expected: .byte 0x00,0x11,0x22,0x33,0x44,0x55,0x66,0x77,0x88,0x99,0xaa,0xbb,0xcc,0xdd,0xee,0xff
.balign 4
control: .long 16, 279, 3, 0 /* cmsg len, SOL_ALG, ALG_SET_OP, decrypt */
iov: .long cipher, 16
msg: .long 0, 0, iov, 1, control, 16, 0
.bss
.balign 4
digest: .space 16
.section .note.GNU-stack,"",%progbits

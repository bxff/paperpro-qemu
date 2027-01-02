/* Same optional public Qt debugger initializer as enable-qml.S, ARM EABI5
 * hard-float variant for the RM2 stock Qt6 runtime. No vendor code.
 * SPDX-License-Identifier: MIT
 */
.syntax unified
.arm
.eabi_attribute 28, 1
.text
.p2align 2
.type enable_qml_debug,%function
enable_qml_debug:
    push {r4,lr}
    mov r0,#1
    bl _ZN20QQmlDebuggingEnabler15enableDebuggingEb
    pop {r4,pc}
.size enable_qml_debug,.-enable_qml_debug
.section .init_array,"aw",%init_array
.p2align 2
.word enable_qml_debug
.section .note.GNU-stack,"",%progbits

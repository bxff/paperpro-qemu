/* Optional, developer-only helper for the exact stock Qt ABI. It calls the
 * public Qt QQmlDebuggingEnabler::enableDebugging(bool) before main, as a
 * Qt application built with QT_QML_DEBUG would. It does not patch Xochitl,
 * expose a network port or implement page-specific actions. The launch
 * configuration must explicitly limit the service and bind it to loopback.
 * SPDX-License-Identifier: MIT
 */
.text
.p2align 2
.type enable_qml_debug,%function
enable_qml_debug:
    stp x29,x30,[sp,#-16]!
    mov x29,sp
    mov w0,#1
    bl _ZN20QQmlDebuggingEnabler15enableDebuggingEb
    ldp x29,x30,[sp],#16
    ret
.size enable_qml_debug,.-enable_qml_debug
.section .init_array,"aw",%init_array
.p2align 3
.xword enable_qml_debug
.section .note.GNU-stack,"",%progbits

/* nRF54L15 secure reset. No compiler prologue may precede CP10/11 enable.
 * SCB->CPACR per CMSIS core_cm33.h, same mask as Nordic SystemInit.
 * Do not assume a debugger or bootloader left coprocessor access enabled.
 */
.syntax unified
.cpu cortex-m33
.thumb
.section .text.boot,"ax",%progbits
.p2align 2
.global boot
.type boot,%function
.thumb_func
boot:
    movw r0, #0xed88
    movt r0, #0xe000
    ldr  r1, [r0]
    orr  r1, r1, #0x00f00000
    str  r1, [r0]
    dsb sy
    isb sy

    ldr  r0, =_load
    ldr  r1, =_data
    ldr  r2, =_edata
1:  cmp  r1, r2
    bhs  2f
    ldr  r3, [r0], #4
    str  r3, [r1], #4
    b    1b
2:  ldr  r1, =_bss
    ldr  r2, =_end
    movs r3, #0
3:  cmp  r1, r2
    bhs  4f
    str  r3, [r1], #4
    b    3b
4:  b.w  app_start
.size boot, .-boot
.ltorg
.global _start
.thumb_set _start, boot

/* nRF54L15 application core, first RAM bank only. No bootloader or partition manager. */
ENTRY(boot)
MEMORY {
 FLASH (rx) : ORIGIN = 0, LENGTH = 0x17D000
 RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 128K
}
SECTIONS {
 .vectors : { KEEP(*(.vectors)) } > FLASH
 .identity : { KEEP(*(.identity)) } > FLASH
 .text : { *(.text*) *(.rodata*) } > FLASH
 .ARM.exidx : { *(.ARM.exidx*) } > FLASH
 .data : { _data = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT > FLASH
 _load = LOADADDR(.data);
 .bss (NOLOAD) : { _bss = .; *(.bss*) *(COMMON) . = ALIGN(4); _end = .; } > RAM
 _stack = ORIGIN(RAM) + LENGTH(RAM);
 ASSERT(((ABSOLUTE(_load) | ABSOLUTE(_data) | ABSOLUTE(_edata) | ABSOLUTE(_bss) | ABSOLUTE(_end)) & 3) == 0, "reset needs word alignment")
 ASSERT(_end + 8192 < _stack, "stack reserve")
}

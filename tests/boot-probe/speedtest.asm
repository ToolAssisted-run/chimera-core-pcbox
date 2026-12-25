; speedtest.asm - measures emulated IDE hard disk and ATAPI CD-ROM speed
; on the free Xi 8088 BIOS with XT-IDE (Chimera issue #881).
;
; Result block at 0000:7E00:
;   +0  4 bytes  "SPD1"
;   +4  word     hdd_ok    (completed IDE WIN_VERIFY commands; expects 64)
;   +6  word     hdd_ticks (elapsed BIOS ticks, ~54.9 ms each, for 64 verifies)
;   +8  word     cd_ok     (completed ATAPI READ(10) commands; expects 8)
;   +A  word     cd_ticks  (elapsed BIOS ticks for 8 seeking CD reads)
;   +C  byte     done      (1 when both benchmarks finished)
;
; 8086 code only. Written for these tests; free to distribute.
        cpu 8086
        bits 16

        section boot start=0 vstart=0x7c00
        cli
        xor ax, ax
        mov ds, ax
        mov es, ax
        mov ss, ax
        mov sp, 0x7c00
        sti
.load:  mov ax, 0x0207
        mov bx, 0x9000
        mov cx, 0x0003
        xor dh, dh
        int 0x13
        jc .load
        jmp 0x0000:0x9000
        times 510 - ($ - $$) db 0
        dw 0xaa55
        times 512 db 0

        section main start=1024 vstart=0x9000

start:
        cli
        cld
        xor ax, ax
        mov ds, ax
        mov es, ax
        mov ss, ax
        mov sp, 0x7c00
        sti
        mov ax, 0x0003
        int 0x10

        ; Clear result block at 0000:7E00
        mov word [0x7e00], 'SP'
        mov word [0x7e02], 'D1'
        mov word [0x7e04], 0
        mov word [0x7e06], 0
        mov word [0x7e08], 0
        mov word [0x7e0a], 0
        mov byte [0x7e0c], 0

        ; ---- 1. Hard disk: 64 alternating-cylinder WIN_VERIFY (0x40) commands
        ; Warm up master drive selection
        call ide_wait
        jc .hdd_done
        xor ah, ah
        int 0x1a
        mov [t0], dx

        mov bp, 64
        xor bx, bx              ; iteration index 0..63
.hdd_loop:
        ; Alternate near track 0 and near track 300 to force full-stroke seeks
        test bl, 1
        jnz .hdd_high
        mov ax, bx
        jmp .hdd_cyl
.hdd_high:
        mov ax, 300
        sub ax, bx
.hdd_cyl:
        call ide_verify
        jc .hdd_done
        inc word [0x7e04]
        inc bx
        dec bp
        jnz .hdd_loop
.hdd_done:
        xor ah, ah
        int 0x1a
        sub dx, [t0]
        mov [0x7e06], dx

        ; ---- 2. CD-ROM: warm-up 1-sector read (clears UNIT ATTENTION), then
        ; 8 multi-sector READ(10) commands (64 sectors = 128 KiB each, 1 MiB total)
        ; so 8x vs turbo shows a large, unmistakable tick gap.
        mov byte [pk_read + 5], 16
        mov byte [pk_read + 8], 1
        call atapi_retry
        jc .cd_done
        test al, 0x01
        jnz .cd_done

        xor ah, ah
        int 0x1a
        mov [t0], dx

        mov byte [pk_read + 8], 64
        mov si, cd_lbas
        mov bp, 8
.cd_loop:
        lodsb
        mov [pk_read + 5], al
        push si
        push bp
        mov si, pk_read
        mov di, 0x8400
        call atapi_packet
        pop bp
        pop si
        jc .cd_done
        test al, 0x01
        jnz .cd_done
        inc word [0x7e08]
        dec bp
        jnz .cd_loop
.cd_done:
        xor ah, ah
        int 0x1a
        sub dx, [t0]
        mov [0x7e0a], dx
        mov byte [0x7e0c], 1

.halt:
        hlt
        jmp .halt

; Verify 16 sectors at cylinder AX, head 0, sector 1 on master XT-IDE (300h).
; Carry set on timeout or error.
ide_verify:
        push ax
        push bx
        call ide_wait
        jc .fail2
        mov dx, 0x306           ; master, head 0
        mov al, 0xa0
        out dx, al
        call ide_wait
        jc .fail2
        mov dx, 0x302           ; sector count = 16
        mov al, 16
        out dx, al
        inc dx                  ; sector number = 1
        mov al, 1
        out dx, al
        pop bx
        pop ax
        push ax
        push bx
        mov dx, 0x304           ; cylinder low
        out dx, al
        inc dx                  ; cylinder high
        mov al, ah
        out dx, al
        mov dx, 0x307           ; command: WIN_VERIFY (0x40)
        mov al, 0x40
        out dx, al
        call ide_wait
        jc .fail2
        test al, 0x01           ; ERR bit?
        jnz .fail2
        pop bx
        pop ax
        clc
        ret
.fail2:
        pop bx
        pop ax
        stc
        ret

atapi_retry:
        mov bp, 4
.again: push bp
        mov si, pk_read
        mov di, 0x8400
        call atapi_packet
        pop bp
        jc .out
        test al, 0x01
        jz .out
        dec bp
        jnz .again
.out:   ret

atapi_packet:
        push si
        call ide_wait
        jc .fail
        mov dx, 0x306           ; slave
        mov al, 0xb0
        out dx, al
        call ide_wait
        jc .fail
        mov dx, 0x301           ; no DMA
        xor al, al
        out dx, al
        mov dx, 0x304           ; 2048-byte limit
        out dx, al
        inc dx
        mov al, 0x08
        out dx, al
        mov dx, 0x307
        mov al, 0xa0            ; PACKET
        out dx, al
        call atapi_wait
        jc .fail
        test al, 0x01
        jnz .done
        test al, 0x08
        jz .done
        pop si
        push si
        mov cx, 6
.pk:    lodsw
        mov dx, 0x308
        xchg al, ah
        out dx, al
        xchg al, ah
        mov dx, 0x300
        out dx, al
        loop .pk
.data:  call atapi_wait
        jc .fail
        test al, 0x01
        jnz .done
        test al, 0x08
        jz .done
        mov dx, 0x304
        in al, dx
        mov cl, al
        inc dx
        in al, dx
        mov ch, al
        inc cx
        shr cx, 1
        mov di, 0x8400          ; reuse 2 KiB scratch buffer for each DRQ chunk
.rd:    mov dx, 0x300
        in al, dx
        mov dx, 0x308
        mov ah, al
        in al, dx
        xchg al, ah
        stosw
        loop .rd
        jmp .data
.done:  pop si
        clc
        ret
.fail:  pop si
        mov al, 0xff
        stc
        ret

atapi_wait:
        mov bx, 64
.o:     mov dx, 0x307
        mov cx, 0xffff
.w:     in al, dx
        cmp al, 0xff
        je .gone
        test al, 0x80
        jz .ok
        loop .w
        dec bx
        jnz .o
.gone:  stc
        ret
.ok:    clc
        ret

ide_wait:
        push bx
        mov bx, 8
.o:     mov dx, 0x307
        mov cx, 0xffff
.w:     in al, dx
        cmp al, 0xff
        je .gone
        test al, 0x80
        jz .done
        loop .w
        dec bx
        jnz .o
.gone:  pop bx
        stc
        ret
.done:  pop bx
        clc
        ret

t0:      dw 0
cd_lbas: db 0, 100, 16, 110, 32, 100, 48, 110
pk_read: db 0x28, 0, 0, 0, 0, 16, 0, 0, 1, 0, 0, 0

        times 3584 - ($ - $$) db 0

; stage.s: the release disk's first file, MAISEYLOAD/TCM (tools/reldisk.py stage_prg; docs/design/release.md,
; "The boot stage"). LOAD"*",8,1 and RUN: a few blocks the KERNAL loads, which pull the hook PRG (HNAME, at
; interleave 13 behind it) over a two-bit wire to $0801 and start its installer at 2061 as RUN would; the
; installer's RTS goes back through this SYS to READY. Lane D's first stage (experiments/gcr/ldb.s) cut down
; for this one payload: same wire, same checks, same fallback.
;
; The wire is Michael Steil's fastboot1541 (github.com/mist64/fastboot1541, start.s; licence: "Do anything
; you want with it, but giving credit and emailing me about its use is very much appreciated"): the drive
; releases CLK (ready), the C64 releases DATA (go) at a raster line with no badline in reach, the drive puts
; four bit pairs on CLK and DATA 8 cycles apart, the C64 reads them 8 apart, holds DATA again, the drive holds
; CLK. His nybble table, the VIC-bank EOR and both timed sequences (rb from r2, the drive's wc to $E9AE) are
; kept cycle for cycle. Ours around it: the T/S chain walk through the DOS's job read, each block's link
; track ahead of its 254 data bytes, PAL/NTSC timing, the checks, the fallback.
;
; FLAG ($03FF; $02A7 is the hook's live stub) at the installer's entry: 0 the wire, 1 the fallback (the
; KERNAL's LOAD"HNAME",dev,1), 2 ILOAD hooked (the hook, a cartridge): its LOAD at once. Fallback on: the
; device not 8; the drive's ROM at $D586 not the 1541's (before any M-W); no command channel; the drive part
; not starting (0.73 s); a block's link late (8.8 s: spin-up, retries) or a byte (0.73 s); the chain not HB
; blocks; the XOR not CK (a disk rewritten after the build). A failed fallback: NEW and BASIC's error (?FILE NOT FOUND and the like).
; Contracts: device 8 alone on the bus (the drive part checks its jumpers: the ready test reads all of
; $1800); YSCROLL 3, no sprites, no NMI during the transfer (IRQs off ~6 s). Overwrites $C000-$C0F1 (the
; receiver), $02, $FB-$FE, $03FF, $07FF-$0800, up to 253 bytes past END, CIA 2 timer A's latch; BASIC's $2D-$32 = END, as a LOAD of the hook
; leaves them. Drive: buffers 0 and 2, $06/$07, $F9. Ours, public domain, but the wire (see above).
.setcpu "6502"
.include "stagecfg.inc"         ; reldisk: T0, S0 (the hook's first block), HN, HB (its blocks), CK, END, SIG0..2, HNAME
SETLFS = $ffba
SETNAM = $ffbd
OPEN   = $ffc0
CHKIN  = $ffc6
CHKOUT = $ffc9
CLRCHN = $ffcc
CHRIN  = $ffcf
CHROUT = $ffd2
LOAD   = $ffd5
CLALL  = $ffe7
RCV    = $c000
ENT    = 2061                   ; the hook's installer (its stub is 10 SYS2061 too)
FLAG   = $03ff
DRV    = $0500                  ; the drive part, buffer 2 (M-W's low byte is the chunk's offset: <DRV = 0)
ck     = $02                    ; the data's XOR
to     = $fb                    ; timeout, middle byte
fl     = $fc                    ; the block's link track (0: the last); M-R's index; cmd's end
to2    = $fd                    ; timeout, high byte
nbk    = $fe                    ; blocks to come

        .org $07ff
        .word $0801
        .word bl1, 10
        .byte $9e, "2061", 0
bl1:    .word 0
.assert * = ENT, error, "stage: the SYS address"
        ldx #RCVN
cp:     lda rcvi - 1,x
        sta RCV - 1,x
        dex
        bne cp
        stx FLAG
        ldy #4                  ; $2D-$32: BASIC's variables after the hook, not inside its installer
pe:     lda #<END
        sta $2d,y
        lda #>END
        sta $2e,y
        dey
        dey
        bpl pe
        sei                     ; a frame's cycles on CIA 2 timer A, line 255 to 255 (once a frame on every
        dex                     ; VIC): $4CC8 PAL, else NTSC timing (NTSC, old NTSC, PAL-N clock 1.02 MHz)
        stx $dd04
        stx $dd05
w1:     cpx $d012
        bne w1
        lda #$11                ; load $FFFF, run
        sta $dd0e
w2:     cpx $d012
        beq w2
w3:     cpx $d012
        bne w3
        lda $dd05
        ldy #$08                ; stopped, as the KERNAL left it
        sty $dd0e
        cli
        cmp #$ff - $4c
        beq pal
        lda #$ea                ; NOP NOP: the first read 15 cycles after the go, not 14 (see rbd)
        sta rbd
pal:    lda $0331               ; ILOAD not the ROM's: that LOAD beats the wire, and after the hook's QUIT
        cmp #>$f4a5             ; the DOS has no master ID (every job read fails)
        bne hk
        lda $0330
        cmp #<$f4a5
        beq dv
hk:     inc FLAG
fb:     inc FLAG
        jmp tl
dv:     ldx $ba
        cpx #8
        bne fb
        lda #15
        tay
        jsr SETLFS              ; 15,8,15
        lda #0
        jsr SETNAM
        jsr OPEN                ; no name: no bus traffic
        bcs fb
        ldx #mrc - cms
        lda #mrc - cms + 6
        jsr cmd                 ; M-R $D586,3
        jsr CLRCHN
        ldx #15
        jsr CHKIN
        bcs fb
        ldx #0
mr:     stx fl
        jsr CHRIN
        ldx fl
        cmp sig,x
        bne fb                  ; not a 1541's ROM (the drive part calls $D586 and $E9AE)
        inx
        cpx #3
        bne mr
        jsr CLRCHN
        ldy #0                  ; M-W 32 at a time
mw:     sty cms + 3
        ldx #0
        lda #6
        jsr cmd
m2:     lda drvi,y
        jsr CHROUT
        iny
        tya
        and #31
        bne m2
        jsr CLRCHN              ; UNLISTEN: the drive runs the M-W
        cpy #(DRVN + 31) & $e0
        bcc mw
        ldx #mec - cms
        lda #mec - cms + 5
        jsr cmd
        jsr CLRCHN              ; the M-E runs after this UNLISTEN; no ATN from here on
        jmp RCV
cf:     pla                     ; cmd's error: its return address off, so the installer's RTS finds the SYS's
        pla
        bcs fb
; cmd: CHKOUT 15, cms from X up to A (not included); the fallback on an error.
cmd:    sta fl
        txa
        pha
        ldx #15
        jsr CHKOUT
        pla
        bcs cf
        tax
c1:     lda cms,x
        jsr CHROUT
        inx
        cpx fl
        bne c1
        rts
cms:    .byte "M-W", <DRV, >DRV, 32
mec:    .byte "M-E", <DRV, >DRV
mrc:    .byte "M-R", $86, $d5, 3
sig:    .byte SIG0, SIG1, SIG2

; ---- the receiver, copied to RCV ----
rcvi:
        .org RCV
rcv:    sei
        lda $dd00
        pha                     ; the KERNAL's port value, back at the end
        lda #$23                ; DATA held: not ready (VIC bank 0: bits 0, 1 read 1, see the EOR)
        sta $dd00
        lda #HB
        sta nbk
        ldx #0
        stx ck
        stx to
w0:     bit $dd00
        bvc blk                 ; CLK held: the drive part runs
        dex
        bne w0
        dec to
        bne w0                  ; 0.73 s
        beq tmo
blk:    jsr rbl                 ; the link track first
        sta fl
        ldy #0
bl:     jsr rb
ds:     sta $07ff,y             ; block 0 starts with the load address
        eor ck
        sta ck
        iny
        cpy #254
        bne bl
        tya
        clc
        adc ds + 1
        sta ds + 1
        bcc b2
        inc ds + 2
b2:     dec nbk
        beq en
        lda fl
        bne blk
        beq tmo                 ; the chain ended early (the drive part stopped there too)
en:     lda ck                  ; HB blocks (the drive part stopped): the last, and the hook's data?
        eor #CK
        ora fl
        beq ok
        bne tmo
; rb: a byte (fastboot1541's receive). The drive's ready (CLK released) within 0.73 s, rbl (a block's link:
; the drive reads the block first, maybe spinning up) 8.8 s; else tmo, rb's return dropped. X lost, Y kept.
rbl:    lda #12
        .byte $2c
rb:     lda #1
        sta to2
        ldx #0
        stx to
r0:     bit $dd00
        bvs r1
        dex
        bne r0
        dec to
        bne r0
        dec to2
        bne r0
        pla
        pla
tmo:    inc FLAG                ; anything unexpected
ok:     pla
        sta $dd00
tl:     lda #0                  ; main's fallbacks come in here, FLAG set
        sta $0800               ; the load address's high byte went there
        cli
        jsr CLALL               ; lfn 15 out of the KERNAL's table (the installer opens it again)
        lda FLAG
        beq go
        lda #1                  ; the KERNAL's LOAD"HNAME",dev,1
        ldx $ba
        ldy #1
        jsr SETLFS
        lda #HN
        ldx #<nm
        ldy #>nm
        jsr SETNAM
        lda #0
        jsr LOAD
        bcc go
        sta fl                  ; the KERNAL's error: NEW (what is at $0801 is a part of the hook; $2D-$32 back),
        jsr $a644               ; direct mode (no IN 10: the line is gone), then BASIC's LOAD error: ?FILE NOT
        ldx #$ff                ; FOUND, ?DEVICE NOT PRESENT, BREAK
        stx $3a
        lda fl
        jmp $e0f9
go:     jmp ENT
r1:     lda $d012               ; no badline within the byte: not on a line 2 mod 8 at 50 and on
        cmp #50
        bcc r2
        and #7
        cmp #2
        beq r1
r2:     lda #$03                ; DATA released: go
        sta $dd00
        pha                     ; 3
        pla                     ; 4
rbd:    .byte $24, $ea          ; 3: BIT $EA; NOP NOP (4) unless PAL: the C64's 8 cycles are 7.82 us there
                                ; against the drive's 8, and the drive's first write comes 7..14 us after
                                ; the go (its 7-cycle poll), so the reads start in 14..15 us (PAL 14 cycles
                                ; 14.21, NTSC 15 cycles 14.67)
        lda $dd00               ; bits 7, 6
        lsr
        lsr
        eor $dd00
        lsr
        lsr
        eor $dd00
        lsr
        lsr
        eor $dd00
        ldx #$23                ; DATA held: not ready
        stx $dd00
        rts
nm:     .byte HNAME
rend:
RCVN    = rend - RCV
.assert RCVN < 256, error, "stage: the receiver's copy loop"
        .org rcvi + RCVN

; ---- the drive part, M-W'd to DRV ----
drvi:
        .org DRV
        lda $1800
        and #$60
        bne ab                  ; device number jumpers not 0: the wire's ready test would never pass
        lda #HB
        sta cn
        lda #$08
        sta $1800               ; CLK held: running
        lda #T0
        ldx #S0
nb:     sta $06                 ; buffer 0's job: the T/S
        stx $07
        lda #0
        sta $f9                 ; the buffer $D586 reads into: 0 ($0300)
        cli
        jsr $d586               ; the DOS's read (job $80), retries and all; an error ends in the DOS
        sei
        bit $1800
        bmi st                  ; ATN: the C64 gave up and is talking to the bus
        ldx #0                  ; bytes 0, 2, 3, .. 255: the link track, then the data
sl:     stx ix
        lda $0300,x
        eor #3                  ; fastboot1541 from here: the receiver's VIC bank bits
        pha
        lsr
        lsr
        lsr
        lsr
        tax
        ldy enc,x
        ldx #0
        stx $1800               ; ready: lines released
        pla
        and #$0f
        tax
        lda enc,x
wc:     ldx $1800
        bne wc                  ; the C64 released DATA
        sta $1800
        asl
        and #$0f
        sta $1800
        tya
        nop
        sta $1800
        asl
        and #$0f
        sta $1800
        jsr $e9ae               ; CLK held 10 cycles later
        ldx ix
        inx
        beq dn
        cpx #1
        bne sl
        inx                     ; byte 1 (the link sector) is not sent
        bne sl
dn:     dec cn
        beq st                  ; HB blocks: done whatever the link says (the C64 checks it)
        ldx $0301
        lda $0300
        bne nb
st:     lda #0
        sta $1800               ; lines released, back to the DOS
ab:     cli
        rts
enc:    .byte %1111, %0111, %1101, %0101, %1011, %0011, %1001, %0001
        .byte %1110, %0110, %1100, %0100, %1010, %0010, %1000, %0000
ix:     .byte 0
cn:     .byte 0
dend:
DRVN    = dend - DRV
.assert DRVN <= 224, error, "stage: the drive part (the M-W loop's end test)"

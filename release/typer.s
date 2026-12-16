; typer.s: the release disk's README reader (tools/reldisk.py typer_prg). LOAD"README",8 and RUN: it types
; README TEXT (a SEQ file on the device it was loaded from) a character at a time, a screen a page; a key
; turns the page, SHIFT types at full speed, RUN/STOP leaves. The last page has no prompt and stays until
; RUN/STOP (owner, 2026-12-16: a key there is not leave to go). Leaving puts back what it touched (the
; font, the colours, the case switch) and clears the screen, like RUN/STOP-RESTORE, then READY. KERNAL
; calls only, so it runs with the hook installed or not; on its way out, on a 1541 only, an M-R and an
; M-W (LOAD"*" is the first file again).
; Ours, public domain. Its font is Hoshi (release/hoshi.png, CC0; docs/design/release.md),
; the lower/upper set copied to $3000 with its reverse at $3400.
CHROUT  = $ffd2
CHRIN   = $ffcf
GETIN   = $ffe4
SETNAM  = $ffbd
SETLFS  = $ffba
OPEN    = $ffc0
CLOSE   = $ffc3
CHKIN   = $ffc6
CLRCHN  = $ffcc
READST  = $ffb7
STOP    = $ffe1
LF      = 2
CHARS   = $3000
ROWS    = 23                    ; lines a page; the prompt takes the 24th row, the 25th stays clear

        .org $07ff
        .word $0801
        .word bl1, 10
        .byte $9e, "2061", 0
bl1:    .word 0
        lda $d018              ; what we touch, kept for the way out
        sta keep+0
        lda $d020
        sta keep+1
        lda $d021
        sta keep+2
        lda $0286
        sta keep+3
        lda $0291
        sta keep+4
        ldx #0
c0:     .repeat 4, i
        lda font+i*256,x
        sta CHARS+i*256,x
        eor #$ff
        sta CHARS+$400+i*256,x
        .endrep
        inx
        bne c0
        stx $d020               ; black border and background, light grey text
        stx $d021
        lda #15
        sta $0286
        lda #$1c                ; screen $0400, characters $3000
        sta $d018
t0:     lda hello,x             ; clear, the case switch locked
        jsr CHROUT
        inx
        cpx #hello_n
        bne t0
        lda #fn_n
        ldx #<fn
        ldy #>fn
        jsr SETNAM
        ldx $ba                 ; the device we came from (LOAD"README",8: 8); 8 if none
        cpx #8
        bcs t1
        ldx #8
t1:     stx dev
        lda #LF
        ldy #LF
        jsr SETLFS
        jsr OPEN
        bcs out
        ldx #LF
        jsr CHKIN
        bcs out
        lda #ROWS
        sta row
next:   jsr CHRIN
        tax
        jsr READST
        sta st
        and #$bf                ; anything but EOF: an error, the byte is not text
        bne out
        txa
        jsr CHROUT
        cmp #$0d
        bne t2
        dec row
        bne t2
        bit st
        bvs end                 ; the last line fills the page: no prompt for a page that is not there
        jsr page
        bcs out
t2:     jsr STOP
        beq out
        lda $028d               ; SHIFT: no delay
        lsr
        bcs t4
        ldy #3                  ; about 4 ms a character (3 x 256 x 5 cycles)
        ldx #0
t3:     dex
        bne t3
        dey
        bne t3
t4:     bit st
        bvc next                ; EOF came with that byte
end:    jsr STOP                ; the last page stays, no prompt, until RUN/STOP
        bne end
out:    jsr CLRCHN
        lda keep+0              ; the font, the colours and the case switch as they were
        sta $d018
        lda keep+1
        sta $d020
        lda keep+2
        sta $d021
        lda keep+3
        sta $0286
        lda keep+4
        sta $0291
        lda #0
        sta $d4                 ; quote, reverse and insert off: RUN/STOP inside LOAD"..." still clears
        sta $c7
        sta $d8
        lda #$93                ; a clear screen in the colours we found
        jsr CHROUT
o1:     jsr STOP                ; RUN/STOP let go first: BASIC would see it held and print BREAK
        beq o1
        lda #LF
        jsr CLOSE
        lda #mrd_n              ; a 1541 (release/stage.s's check: its ROM at $D586) forgets README as the
        ldx #<mrd               ; last file loaded, so LOAD"*" is the first file again; other drives are
        ldy #>mrd               ; left alone
        jsr c15
        bcs x9
        ldx #15
        jsr CHKIN
        bcs x9
        ldx #0
x0:     stx row
        jsr CHRIN
        ldx row
        cmp sig,x
        bne x9
        inx
        cpx #3
        bne x0
        jsr CLRCHN
        lda #15
        jsr CLOSE
        lda #mwr_n
        ldx #<mwr
        ldy #>mwr
        jsr c15
x9:     jsr CLRCHN
        lda #15
        jsr CLOSE
        lda #0
        sta $c6                 ; keys pressed while it typed or closed are not typed at READY
        rts
; c15: the command channel opened with the command at YX, A bytes
c15:    jsr SETNAM
        lda #15
        ldx dev
        tay
        jsr SETLFS
        jmp OPEN
; page: the prompt, a key, a clear screen (C: RUN/STOP)
page:   jsr CLRCHN              ; GETIN reads the keyboard only with the file not the input
        ldx #0
p0:     lda more,x
        jsr CHROUT
        inx
        cpx #more_n
        bne p0
        lda #0
        sta $c6                 ; the keyboard buffer emptied: a key pressed while it typed does not turn this page
p1:     jsr STOP
        beq p2
        jsr GETIN
        beq p1
        lda #$93
        jsr CHROUT
        lda #ROWS
        sta row
        ldx #LF
        jmp CHKIN               ; C from CHKIN: 0, the file is the input again
p2:     sec
        rts

hello:  .byte $93, $08
hello_n = * - hello
more:   .byte $12, " any key: more  run/stop: out ", $92   ; ASCII lower case: PETSCII capitals
more_n  = * - more
fn:     .byte "README TEXT,S,R"
fn_n    = * - fn
mrd:    .byte "M-R", $86, $d5, 3
mrd_n   = * - mrd
sig:    .byte $a9, $80, $d0     ; ldboot.SIG: stock 1541, 1541-II, JiffyDOS 1541-II
mwr:    .byte "M-W", $7e, 0, 1, 0   ; the DOS's last-LOAD track ($7E, 0 from power-on; set by a SA 0/1 open
mwr_n   = * - mwr               ; at $D9EF): 0, "*" the first file. I does not clear it
dev:    .byte 8
row:    .byte 0
st:     .byte 0
keep:   .res 5                  ; $D018 $D020 $D021 $0286 $0291 as RUN found them
font:   .incbin "hoshi.chr"        ; sfont.charset(release/hoshi.png); tools/test_reldisk.py checks it

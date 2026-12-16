; FORMAT: fast disk formatter, a PRG for a stock KERNAL (docs/design/fast-format.md). No fast wire: it talks to the
; drive's command channel (open 15) with M-W / M-R and the drive's own job queue. 1541: uploads fmt1541 (the track
; formatter) and has the drive run it track by track, then the DOS's quick N0:name writes BAM and directory.
; Usage: LOAD"FORMAT",8 : RUN. It asks device, name, ID, and a Y/N before it erases anything. A blank ID is the DOS's
; quick format (name only; the disk must have been formatted before).

CHROUT = $ffd2
CHRIN  = $ffcf
GETIN  = $ffe4
STOP   = $ffe1
SETLFS = $ffba
SETNAM = $ffbd
OPEN   = $ffc0
CLOSE  = $ffc3
CHKIN  = $ffc6
CHKOUT = $ffc9
CLRCHN = $ffcc
PLOT   = $fff0
RDTIM  = $ffde
ptr    = $fb            ; string / data pointers (stock free zero page)
ptr2   = $fd

        .segment "LOADADDR"
        .word $0801
        .segment "BASIC"
        .word nextl, 10
        .byte $9e, "2061", 0
nextl:  .word 0
        .segment "CODE"

start:  lda #$93
        jsr CHROUT
        lda #<s_title
        ldy #>s_title
        jsr puts
; device
        lda #<s_dev
        ldy #>s_dev
        jsr ask
        lda #8
        ldx blen
        beq dv2
        lda #0
        ldx #0
dv1:    sta ptr2                ; a = a*10 + digit
        asl
        asl
        adc ptr2
        asl
        sta ptr2
        lda buf,x
        and #$0f
        clc
        adc ptr2
        inx
        cpx blen
        bcc dv1
dv2:    sta dev
        cmp #8
        bcc dvbad               ; 8..30 only
        cmp #31
        bcc dv3
dvbad:  jmp start
dv3:
; name
        lda #<s_name
        ldy #>s_name
        jsr ask
        lda blen
        beq start               ; a name is required: ask again from the top
        sta nlen
        ldx #15
nm1:    lda buf,x
        sta name,x
        dex
        bpl nm1
; id
        lda #<s_id
        ldy #>s_id
        jsr ask
        lda blen
        sta ilen
        beq ig
        cmp #2
        bne start               ; two characters or none
        lda buf
        sta id1
        lda buf+1
        sta id2
; confirm
ig:     lda #<s_erase
        ldy #>s_erase
        jsr puts
        lda dev
        jsr dec2
        lda #<s_yn
        ldy #>s_yn
        jsr puts
cf:     jsr GETIN
        cmp #'N'
        bne cf0
        jmp quit
cf0:
        cmp #'Y'
        bne cf
        lda #13
        jsr CHROUT
; probe the drive: UI answers with its DOS name (the same on 1541, 1541-II, JiffyDOS; 1581 differs)
        jsr open15
        bcc op1
        jmp nodrv
op1:    lda #<c_ui
        sta ptr
        lda #>c_ui
        sta ptr+1
        lda #2
        jsr send
        jsr rdline
        ldx #0
pr1:    lda buf,x
        cmp #'1'
        bne pr2
        lda buf+1,x
        cmp #'5'
        bne pr2
        lda buf+2,x
        cmp #'4'
        bne pr3
        jmp is41
pr3:    cmp #'8'
        bne pr2
        jmp is81
pr2:    inx
        cpx #40
        bcc pr1
nodrv:  lda #<s_nodrv
        ldy #>s_nodrv
        jsr puts
        jmp quit
is81:   lda ilen
        bne f81                 ; blank ID: quick, no cylinders
        jmp bam
f81:    ldx #0                  ; the ROM must be the one the drive code was written for: 8 bytes at each routine it calls
sg0:    stx zc
        lda sig,x
        sta maddr
        lda sig+1,x
        sta maddr+1
        jsr mr
        ldx zc
        ldy #0
sg1:    lda rbuf,y
        cmp sig+2,x
        bne sgb
        inx
        iny
        cpy #8
        bcc sg1
        inx
        inx
        cpx #30
        bcc sg0
        lda #<c_i0              ; a disk in it? (I0 answers 74 when not)
        sta ptr
        lda #>c_i0
        sta ptr+1
        lda #2
        jsr send
        jsr rdline
        lda buf                 ; only 74 (drive not ready) refuses: a blank or foreign disk answers 21 to 23 or 71, and is what we are here for
        cmp #'7'
        bne sg2
        lda buf+1
        cmp #'4'
        bne sg2
sgd:    lda #<s_nodisk
        ldy #>s_nodisk
        jsr puts
        jmp quit
sgb:    lda #<s_badrom
        ldy #>s_badrom
        jsr puts
        jmp quit
sg2:    jsr RDTIM               ; start time (the elapsed seconds are printed at the end)
        sta t0
        stx t0+1
        lda #$1b                ; the 1581's job slot 8: code $0a, track/sector $1b, buffer $0b00
        sta jts
        lda #$0a
        sta jca
        lda #<s_up
        ldy #>s_up
        jsr puts
        lda #<drv81
        sta ptr2
        lda #>drv81
        sta ptr2+1
        lda #0
        sta maddr
        lda #$0b
        sta maddr+1
        lda #<drv81len
        sta rem
        lda #>drv81len
        sta rem+1
        jsr upload
        lda #<drv81v            ; the verify routine, in buffer 7
        sta ptr2
        lda #>drv81v
        sta ptr2+1
        lda #0
        sta maddr
        lda #$0a
        sta maddr+1
        lda #<drv81vlen
        sta rem
        lda #>drv81vlen
        sta rem+1
        jsr upload
        lda #<s_cyl
        ldy #>s_cyl
        jsr puts
        sec
        jsr PLOT
        stx prow
        sty pcol
        lda #1                  ; exec job $e0 at track 1: the drive formats all 80 cylinders in one go, with its
        sta jt                  ; interrupts off, so the bus is not touched; it pulses DATA once per cylinder, CLK
        lda #0                  ; when done, CLK+DATA on an error (read at $dd00, relative to the idle level)
        sta jt+1
        lda #$e0
        sta jc
        lda #0
        sta cyl
        jsr post
        lda #4
        jsr wj
        sei
        lda $dd00
        and #$c0
        sta idle
pl0:    lda #0
        sta acc
        lda #8
        sta tmo
        ldx #0
        ldy #0
pl1:    lda $dd00
        and #$c0
        eor idle
        bne pl2
        dey
        bne pl1
        dex
        bne pl1
        dec tmo
        bne pl1
        beq pend                ; no pulse for about 7 s: give up waiting
pl2:    ora acc
        sta acc
        lda $dd00
        and #$c0
        eor idle
        bne pl2
        lda acc
        cmp #$80
        bne pl4
        inc cyl                 ; one cylinder done
        clc
        ldx prow
        ldy pcol
        jsr PLOT
        lda cyl
        jsr dec2
        lda cyl
        cmp #81
        bcc pl0
        bcs pend
pl4:    cmp #$40
        beq pend
        cmp #$c0
        bne pl0                 ; noise: keep listening
pend:   cli
        jsr RDTIM
        sta t1
        stx t1+1
        lda #20
        sta tmo
pe0:    lda #30
        jsr wj
        lda #0                  ; the DOS's job status (0 or >= $80: not yet)
        sta maddr+1
        lda jca
        sta maddr
        jsr mr
        lda rbuf
        beq pe2
        bmi pe2
        bpl pe3
pe2:    dec tmo
        bne pe0
pe3:    lda cyl
        sta trk
        lda rbuf
        cmp #1
        beq h81
        bpl pe1
        lda #2                  ; never finished
pe1:    jmp jerr
; the header: zero the buffer, then the DOS's header fields, write track 40 sector 0
h81:    lda t1                  ; elapsed jiffies / 60 = seconds (NTSC; about 20% more on PAL)
        sec
        sbc t0
        sta dl
        lda t1+1
        sbc t0+1
        sta dh
        ldy #0
sc1:    lda dl
        sec
        sbc #60
        tax
        lda dh
        sbc #0
        bcc sc2
        sta dh
        stx dl
        iny
        bne sc1
sc2:    lda #' '
        jsr CHROUT
        tya
        jsr dec2
        lda #'S'
        jsr CHROUT
        lda #13
        jsr CHROUT
        lda #0
        sta maddr
        lda #$0b
        sta maddr+1
        lda #<zero
        sta ptr2
        lda #>zero
        sta ptr2+1
        lda #8
        sta zc
z1:     lda #32
        jsr mw
        lda maddr
        clc
        adc #32
        sta maddr
        dec zc
        bne z1
        lda #0
        sta maddr
        lda #<hd1
        sta ptr2
        lda #>hd1
        sta ptr2+1
        lda #4
        jsr mw
        ldx #0
hb1:    cpx nlen
        bcs hb2
        lda name,x
        bne hb3
hb2:    lda #$a0
hb3:    sta buf,x
        inx
        cpx #16
        bcc hb1
        lda #$a0
        sta buf+16
        sta buf+17
        sta buf+20
        sta buf+23
        sta buf+24
        lda id1
        sta buf+18
        lda id2
        sta buf+19
        lda #'3'
        sta buf+21
        lda #'D'
        sta buf+22
        lda #4
        sta maddr
        lda #<buf
        sta ptr2
        lda #>buf
        sta ptr2+1
        lda #25
        jsr mw
        lda #40
        ldx #$90
        jsr job
        cmp #2                  ; the 1581's write job leaves 0 for ok
        bcc bm0
        jmp jerr
bm0:    ldx #3                  ; the quick N0 takes the ID from the first BAM sector: its link, 'D', ~'D', the ID, flags
bm1x:   lda hd2,x
        sta buf,x
        dex
        bpl bm1x
        lda id1
        sta buf+4
        lda id2
        sta buf+5
        lda #$c0
        sta buf+6
        lda #0
        sta buf+7
        sta maddr
        lda #$0b
        sta maddr+1
        lda #<zero              ; clear the header's leftovers first (bytes 0-31)
        sta ptr2
        lda #>zero
        sta ptr2+1
        lda #32
        jsr mw
        lda #<buf
        sta ptr2
        lda #>buf
        sta ptr2+1
        lda #8
        jsr mw
        lda #40
        sta jt
        lda #1
        sta jt+1
        lda #$90
        sta jc
        jsr post
        lda #64
        jsr wj
        jmp bam
is41:   lda ilen
        bne full                ; blank ID: quick, no tracks
        jmp bam
full:
        lda #<s_up
        ldy #>s_up
        jsr puts
        lda #<drv
        sta ptr2
        lda #>drv
        sta ptr2+1
        lda #0
        sta maddr
        lda #3
        sta maddr+1
        lda #<drvlen
        sta rem
        lda #>drvlen
        sta rem+1
        jsr upload
        lda #$e0                ; the ID, for the drive code
        sta maddr
        lda #$06
        sta maddr+1
        lda #<id1
        sta ptr2
        lda #>id1
        sta ptr2+1
        lda #2
        jsr mw
        lda #<s_trk
        ldy #>s_trk
        jsr puts
        sec
        jsr PLOT
        stx prow
        sty pcol
        lda #1                  ; bump: the DOS sets its current track (the job code of E1)
        ldx #$c0
        jsr job
        ldx #18                 ; track 18 first, then 1-17 and 19-35: 17 and 19 phase their sector 0 against 18's
tk:     stx trk
        lda #0                  ; the drive's phase byte: the stepper direction to 18, or 0
        cpx #17
        bne tp1
        lda #1
tp1:    cpx #19
        bne tp2
        lda #$ff
tp2:    sta phs
        clc
        ldx prow
        ldy pcol
        jsr PLOT
        lda trk
        jsr dec2
        lda #1                  ; one retry per track: the verify is what keeps a marginal write from passing
        sta retry
tk0:    lda trk
        ldx #$e0
        jsr job
        cmp #1
        beq tk1
        dec retry
        bmi tke
        jmp tk0
tke:    jmp jerr
tk1:    jsr STOP
        bne tk2
        jmp stopd
tk2:
        ldx trk
        cpx #18
        bne tn1
        lda #0                  ; 18/0's header, as the drive built it, kept at $06d8 for the phase
        sta maddr
        lda #6
        sta maddr+1
        jsr mr
        lda #$d8
        sta maddr
        lda #<rbuf
        sta ptr2
        lda #>rbuf
        sta ptr2+1
        lda #5
        jsr mw
        ldx #0
tn1:    inx
        cpx #18
        bne tn2
        inx
tn2:    cpx #36
        bcc tk
; the DOS's own ID, then the quick N0: for BAM and directory
        lda #$12
        sta maddr
        lda #0
        sta maddr+1
        lda #<id1
        sta ptr2
        lda #>id1
        sta ptr2+1
        lda #2
        jsr mw
; seed track 18 sector 0 with a BAM stub (DOS version 'A', our ID) so the quick N0: accepts the disk
        lda #<bs1
        sta ptr2
        lda #>bs1
        sta ptr2+1
        lda #0
        sta maddr
        lda #3
        sta maddr+1
        lda #3
        jsr mw
        lda #$a2
        sta maddr
        lda #<id1
        sta ptr2
        lda #>id1
        sta ptr2+1
        lda #2
        jsr mw
        lda #18
        sta trk
        ldx #$90
        jsr job
        cmp #1
        beq bam
        jmp jerr
bam:    ldx #0
        lda #'N'
        sta buf
        lda #'0'
        sta buf+1
        lda #':'
        sta buf+2
        ldx #0
bm1:    lda name,x
        sta buf+3,x
        inx
        cpx nlen
        bcc bm1
        lda #<buf
        sta ptr
        lda #>buf
        sta ptr+1
        lda nlen
        clc
        adc #3
        jsr send
        jsr rdline
        lda #13
        jsr CHROUT
        lda buf
        cmp #'0'
        bne bad
        lda buf+1
        cmp #'0'
        bne bad
        lda #<s_done
        ldy #>s_done
        jsr puts
        jmp quit
bad:    lda #<s_err
        ldy #>s_err
        jsr puts
        lda #<buf
        ldy #>buf
        jsr puts
        jmp quit
jerr:   pha
        lda #13
        jsr CHROUT
        lda #<s_jerr
        ldy #>s_jerr
        jsr puts
        pla
        cmp #8
        bne je1
        lda #<s_wp
        ldy #>s_wp
        jsr puts
        jmp quit
je1:    pha
        jsr dec2
        lda #<s_ontrk
        ldy #>s_ontrk
        jsr puts
        lda trk
        jsr dec2
        pla
        cmp #6
        bne je2
        lda jts
        cmp #6
        bne je2
        lda #$e7                ; verify failed: where (sectors left, header pointer, byte, y, header or data)
        sta maddr
        lda #6
        sta maddr+1
        jsr mr
        lda #' '
        jsr CHROUT
        ldx #0
je3:    lda rbuf,x
        jsr hex
        inx
        cpx #5
        bcc je3
        lda rbuf+5
        jsr hex
je2:    jmp quit
stopd:  lda #13
        jsr CHROUT
        lda #<s_stop
        ldy #>s_stop
        jsr puts
quit:   lda #13
        jsr CHROUT
        lda #15
        jsr CLOSE
        jsr CLRCHN
        rts

; ---- the drive side: upload and one job
upload:                         ; ptr2 -> code, maddr = drive address, rem = length
up1:    lda #32
        ldx rem+1
        bne up2
        cmp rem
        bcc up2
        lda rem
up2:    sta mlen
        jsr mw0
        lda ptr2                ; advance data pointer, target address, remaining count
        clc
        adc mlen
        sta ptr2
        bcc up3
        inc ptr2+1
up3:    lda maddr
        clc
        adc mlen
        sta maddr
        bcc up4
        inc maddr+1
up4:    lda rem
        sec
        sbc mlen
        sta rem
        bcs up5
        dec rem+1
up5:    lda rem
        ora rem+1
        bne up1
        rts

job:    sta jt                  ; a = track, x = job code; returns the DOS status in a (1 = ok)
        stx jc
        lda #0                  ; sector: the phase byte for the formatter, which echoes its track over it
        cpx #$e0
        bne jq
        lda phs
jq:     sta jt+1
        jsr post
        lda #64                 ; no bus traffic while the job runs inside the drive's IRQ
        ldx jt+1                ; a phased track (17, 19) runs about 0.3 s longer: 1.7 s
        beq jw0
        lda #100
jw0:    jsr wj
        ldy #200
jp1:    sty jw
        lda #0
        sta maddr+1
        lda jca
        sta maddr
        jsr mr
        ldy jw
        lda rbuf
        bpl jdone               ; the DOS replaces the job code by its status when it is through
        dey
        bne jp1
        lda #2                  ; never finished
        rts
jdone:  cmp #1
        bne jx
        ldx jc
        cpx #$e0
        bne jx
        lda rbuf+7              ; the drive code's echo
        cmp jt
        beq jok
        lda #2                  ; ok without our echo: not our code that ran
jx:     rts
jok:    lda #1
        rts

post:   lda jts                 ; track/sector, then the job code
        sta maddr
        lda #0
        sta maddr+1
        lda #<jt
        sta ptr2
        lda #>jt
        sta ptr2+1
        lda #2
        jsr mw
        lda jca
        sta maddr
        lda #<jc
        sta ptr2
        lda #>jc
        sta ptr2+1
        lda #1
        jsr mw
        rts

wj:     sta wn                  ; wait a jiffies (at most 255)
        jsr RDTIM
        sta jw
wj1:    jsr RDTIM
        sec
        sbc jw
        cmp wn
        bcc wj1
        rts

mw:     sta mlen
mw0:    ldx #15
        jsr CHKOUT
        lda #'M'
        jsr CHROUT
        lda #'-'
        jsr CHROUT
        lda #'W'
        jsr CHROUT
        lda maddr
        jsr CHROUT
        lda maddr+1
        jsr CHROUT
        lda mlen
        jsr CHROUT
        ldy #0
mw1:    lda (ptr2),y
        jsr CHROUT
        iny
        cpy mlen
        bne mw1
        jmp CLRCHN

mr:     ldx #15                 ; read the 8 drive bytes at maddr into rbuf
        jsr CHKOUT
        lda #'M'
        jsr CHROUT
        lda #'-'
        jsr CHROUT
        lda #'R'
        jsr CHROUT
        lda maddr
        jsr CHROUT
        lda maddr+1
        jsr CHROUT
        lda #8
        jsr CHROUT
        jsr CLRCHN
        ldx #15
        jsr CHKIN
        ldy #0
mr1:    jsr CHRIN
        sta rbuf,y
        iny
        cpy #8
        bne mr1
        jmp CLRCHN

open15: lda #15
        ldx dev
        ldy #15
        jsr SETLFS
        lda #0
        jsr SETNAM
        jmp OPEN

send:   sta mlen                ; ptr -> command, a = length
        ldx #15
        jsr CHKOUT
        ldy #0
sd1:    lda (ptr),y
        jsr CHROUT
        iny
        cpy mlen
        bne sd1
        jmp CLRCHN

rdline: ldx #15                 ; the command channel's answer, up to its CR, into buf
        jsr CHKIN
        ldy #0
rl1:    jsr CHRIN
        cmp #13
        beq rl2
        cpy #40
        bcs rl1
        sta buf,y
        iny
        bne rl1
rl2:    lda #0
        sta buf,y
        jmp CLRCHN

; ---- screen
puts:   sta ptr
        sty ptr+1
        ldy #0
pu1:    lda (ptr),y
        beq pu2
        jsr CHROUT
        iny
        bne pu1
pu2:    rts

ask:    jsr puts                ; prompt, then one line of input into buf, its length in blen. Our own editor, not
        ldy #0                  ; CHRIN's screen editor: only printable keys, DEL and RETURN, so HOME, CLR and the
as0:    sty blen                ; cursor keys cannot move the input off its line
        lda #0
        sta $cc                 ; the cursor blinks while we wait
as1:    jsr GETIN
        beq as1
        ldx #1
        stx $cc                 ; no more blinking; put back the character under the cursor if it shows reversed
        ldx $cf
        beq as3
        pha
        lda #0
        sta $cf
        ldy $d3
        lda $ce
        sta ($d1),y
        lda $0287
        sta ($f3),y
        pla
as3:    ldy blen
        cmp #13
        beq as2
        cmp #$14                ; DEL
        bne as4
        tya
        beq as0
        dey
        lda #$14
        bne as5
as4:    cpy #16
        bcs as0
        cmp #$22                ; no quote: it would put the editor in quote mode
        beq as0
        cmp #$20
        bcc as0
        cmp #$60
        bcs as0
        sta buf,y
        iny
as5:    jsr CHROUT
        jmp as0
as2:    lda #13
        jmp CHROUT

hex:    pha                     ; a as two hex digits and a space
        lsr
        lsr
        lsr
        lsr
        jsr hx1
        pla
        and #15
        jsr hx1
        lda #' '
        jmp CHROUT
hx1:    cmp #10
        bcc hx2
        adc #6
hx2:    adc #'0'
        jmp CHROUT

dec2:   ldx #'0'-1              ; a (0..99) as two digits
        sec
d21:    inx
        sbc #10
        bcs d21
        adc #10+'0'
        pha
        txa
        cmp #'0'
        bne d22
        lda #' '
d22:    jsr CHROUT
        pla
        jmp CHROUT

s_title: .byte "FAST FORMAT", 13, 13, 0
s_dev:   .byte "DEVICE (8)? ", 0
s_name:  .byte "NAME? ", 0
s_id:    .byte "ID (BLANK: QUICK)? ", 0
s_erase: .byte "ERASE DRIVE ", 0
s_yn:    .byte "? (Y/N) ", 0
s_up:    .byte "SENDING DRIVE CODE", 13, 0
s_trk:   .byte "TRACK ", 0
s_done:  .byte "DONE", 0
s_err:   .byte "ERROR ", 0
s_jerr:  .byte "ERROR ", 0
s_ontrk: .byte " ON TRACK ", 0
s_wp:    .byte "DISK IS WRITE PROTECTED", 0
s_stop:  .byte "STOPPED", 0
s_nodrv: .byte "NO 1541 OR 1581 THERE", 0
s_cyl:   .byte "CYLINDER ", 0
s_nodisk: .byte "NO DISK", 0
s_badrom: .byte "UNKNOWN 1581 ROM", 0
c_ui:    .byte "UI"
c_i0:    .byte "I0"
sig:     .word $c3d6             ; WRTRK
         .byte $a5, $88, $8d, $01, $60, $20, $e3, $cf
         .word $cbf4             ; CMD
         .byte $ea, $8d, $00, $60, $a9, $01, $2c, $00
         .word $cdcc             ; DONE
         .byte $a4, $83, $99, $02, $00, $a0, $80, $c9
bs1:    .byte $12, 1, $41

dev:    .byte 8
trk:    .byte 0
nlen:   .byte 0
ilen:   .byte 0
id1:    .byte 0
id2:    .byte 0
blen:   .byte 0
prow:   .byte 0
pcol:   .byte 0
maddr:  .word 0
mlen:   .byte 0
rem:    .word 0
jt:     .byte 0, 0
jc:     .byte 0
jw:     .byte 0
jts:    .byte 6                 ; the drive's job slot: track/sector address, job code address
jca:    .byte 0
wn:     .byte 0
t0:     .byte 0, 0
t1:     .byte 0, 0
dl:     .byte 0
dh:     .byte 0
cyl:    .byte 0
idle:   .byte 0
acc:    .byte 0
tmo:    .byte 0
zc:     .byte 0
hd1:    .byte $28, 3, $44, 0
hd2:    .byte $28, 2, $44, $bb
zero:   .res 32
retry:  .byte 0
phs:    .byte 0
rbuf:   .res 8
name:   .res 16
buf:    .res 48

drv:
        .ifdef FAULT
        .incbin "../../build/fmt1541f.bin"
        .else
        .incbin "../../build/fmt1541.bin"
        .endif
drvlen = * - drv
drv81:
        .ifdef FAULT81
        .incbin "../../build/fmt1581f.bin"
        .else
        .incbin "../../build/fmt1581.bin"
        .endif
drv81len = * - drv81
drv81v: .incbin "../../build/fmt1581v.bin"
drv81vlen = * - drv81v

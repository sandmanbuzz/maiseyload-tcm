; fmt1581: the 1581 track formatter, uploaded to buffer 8 ($0B00) and run as job $E0 (docs/design/fast-format.md).
; One job formats the whole disk: per cylinder a seek (the DOS's own step command), then per side the DOS's write-track
; routine ($C3D6) with the stock 3.5" parameters. The job runs in the drive's IRQ with interrupts off for about a minute,
; so the host must not talk to the bus meanwhile: progress goes the other way, as pulses on the bus lines the host
; reads without any protocol (a pulse on DATA per finished cylinder; CLK alone for done, both for an error). The ROM
; addresses are those of the stock 1581 ROM and of the FNX's JiffyDOS 1581 ROM (identical at all of them, checked by a dump).
        .setcpu "6502"
        .segment "CODE"

PB      = $4001                 ; CIA port B: b1 DATA out, b3 CLK out (1 pulls the line low)
DATA    = $02
CLK     = $08
side    = $96
cur     = $27                   ; the DOS's head position (1770 track register)
want    = $88                   ; cylinder for the write-track routine
secsz   = $91
secs    = $92
secs2   = $93
sec0    = $94
gap3    = $9a
fill    = $9b                   ; $f5: data from the buffer, else this byte
dirty   = $87
cvalid  = $95
settle  = $98
cmd_rst = $01da
cmd_sk  = $01db
CMD     = $cbf4                 ; a = command: write it, wait for BUSY
WAITIDLE = $cbec
DELAY   = $cbd5                 ; y x about 0.7 ms
MS      = $cbdc                 ; about 1.1 ms
SIDESEL = $cfc0
RESETPTR = $cfb7
WRTRK   = $c3d6
STATUS  = $cd3f                 ; -> a = DOS error code, z set if none
DONE    = $cdcc                 ; the job's end, a = status (1 = ok)

start:  sei
        cld
        lda fill
        sta sv9b
        lda #2
        sta secsz
        lda #10
        sta secs
        sta secs2
        lda #1
        sta sec0
        lda #$23
        sta gap3
        .ifdef FAULT81
        lda #$11                ; negative control: the data written is not zero, the verify must say 6
        .else
        lda #0
        .endif
        sta fill
        lda cmd_rst             ; track 0, as the DOS's own restore does it
        jsr CMD
        jsr WAITIDLE
        lda $6000               ; the restore must end on track 0 (TR00)
        and #4
        bne r0
        lda #2
        jmp fail
r0:     lda #0
        sta cur
        sta want
        sta cyl
        ldy settle
        jsr DELAY
cl:     lda cyl
        sta want
        cmp cur
        beq sd
        sta $6003               ; step: track register = where we are, data register = where to go
        lda cur
        sta $6001
        lda cmd_sk
        jsr CMD
        jsr WAITIDLE
        lda want
        sta cur
        sta $6001
        ldy settle
        jsr DELAY
sd:     lda #0
        sta side
sl:     lda side
        jsr SIDESEL
        jsr RESETPTR
        jsr WRTRK
        jsr STATUS
        bne fail
        jsr verify
        bne fail
        inc side
        lda side
        cmp #2
        bcc sl
        lda #DATA               ; one cylinder done: the host's progress tick
        ldx #1
        jsr pulse
        inc cyl
        lda cyl
        cmp #80
        bcc cl
        lda #0                  ; ok: the DOS's track cache is stale
        sta dirty
        lda #$80
        sta cvalid
        lda sv9b
        sta fill
        lda #CLK                ; done: CLK alone, long
        ldx #6
        jsr pulse
        lda #1
        jmp DONE

fail:   cmp #2                  ; any error is 2 or more to the DOS (it then drops its track cache itself)
        bcs f1
        lda #2
f1:     sta err
        lda sv9b
        sta fill
        lda #CLK|DATA           ; error: both lines, long
        ldx #6
        jsr pulse
        lda err
        jmp DONE

pulse:  sta lines               ; a = the line(s) to pull, x = length in about 1 ms units, then as long released
        stx cnt
        lda PB
        ora lines
        sta PB
p1:     jsr MS
        dec cnt
        bne p1
        lda lines
        eor #$ff
        and PB
        sta PB
        jmp MS

cyl:    .byte 0
sv9b:   .byte 0
err:    .byte 0
lines:  .byte 0
cnt:    .byte 0

; the verify: buffer 7 ($0A00), uploaded apart (the job's own page is full)
        .segment "VERIFY"
verify: lda #1                  ; read sectors 1..10 back one after the other (right after the write, the sectors come
        sta vsec                ; by in order): the 1770's CRC and record-not-found flags, and every byte zero
vs:     lda #0
        sta bad
        lda vsec
        sta $6002
        lda #$80
        jsr CMD
rd:     lda $6000
        lsr                     ; c = BUSY
        bcc rdn
        lsr                     ; c = DRQ
        bcc rd
        lda $6003
        beq rd
        lda #1
        sta bad
        bne rd
rdn:    lda $6000
        and #$1c                ; record not found, CRC error, lost data
        ora bad
        bne vf
        inc vsec
        lda vsec
        cmp #11
        bcc vs
        lda #0
        rts
vf:     lda #6                  ; the DOS's verify error
        rts
vsec:   .byte 0
bad:    .byte 0

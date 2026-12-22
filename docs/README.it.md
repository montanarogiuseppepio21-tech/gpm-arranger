# GPM Arranger: guida in italiano

Trasforma un loop di 8 battute in un arrangiamento completo seguendo una traccia che ti piace.

GPM Arranger ascolta un riferimento house / tech house, ne ricava la struttura battuta per battuta e decide
dove deve suonare ogni traccia del tuo loop. Confronta anche il tuo mix con il riferimento. L'audio viene
analizzato sul tuo computer: i file non vengono mai caricati online. I messaggi del programma sono in inglese.

## Installazione

Serve Python 3.10 o più recente.

```sh
pip install git+https://github.com/montanarogiuseppepio21-tech/gpm-arranger
```

## Riga di comando

```sh
gpm-arranger analyze riferimento.wav
gpm-arranger plan riferimento.wav -t Kick:4 -t Bass:4 -t Stab:8
gpm-arranger mix mio_mix.wav riferimento.wav
```

Ogni traccia del loop si scrive `NOME:BATTUTE`. Il ruolo viene indovinato dal nome; se il nome non basta,
usa `NOME:BATTUTE:RUOLO` (kick, bass, clap, hats, top, perc, chords, pad, lead, vox, fx, music).
Per tracce fuori da 110-140 BPM aggiungi `--bpm`.

## Con un assistente AI

```sh
codex mcp add gpm-arranger -- gpm-arranger
claude mcp add gpm-arranger -- gpm-arranger
```

Poi chiedi, per esempio: "Il mio loop ha Kick, Bass, Clap e Stab da 8 battute: pianifica l'arrangiamento
seguendo *nome traccia*".

Puoi indicare percorsi completi, oppure mettere i file in `Documents/GPM Arranger/references` (riferimenti) e
`Documents/GPM Arranger/bounces` (i tuoi mix) e usare solo il nome.

## Limiti

- Pensato per house e tech house in 4/4 a tempo costante.
- Riconosce famiglie di elementi, non i singoli strumenti.
- Le sezioni sono stime: la precisione su musica commerciale non è ancora stata misurata.

Per tutto il resto vedi il [README in inglese](../README.md). Puoi aprire issue anche in italiano.

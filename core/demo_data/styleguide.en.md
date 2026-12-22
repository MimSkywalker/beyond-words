---
note: this part is hidden, like the properties of a note in Obsidian
---

Linguistics is **the scientific study of language**. This text shows everything the editor can do: *emphasis*, ~~struck text~~, ==highlighted text== and `short code`.
This line starts after a single Enter.

## Phonetics and phonology

The phoneme /tʰ/ is aspirated, and [ˈsɪntæks] is the pronunciation of "syntax". In English, /pʰ/ and /p/ are not two phonemes.[^phoneme] Tags look like this: #phonetics #english

[^phoneme]: No pair of words differs only in aspiration.

![[demo-vowels.png|420]]

### Table of vowels

| Vowel | Place | Example |
| :--- | :---: | ---: |
| /iː/ | front | see |
| /ɑː/ | back | father |
| /æ/ | front | cat |

## Syntax

A sentence is made of phrases:

1. Noun phrase
2. Verb phrase
   - verb
   - complement
3. Prepositional phrase

- [x] Define the sentence
- [ ] Draw a tree

> Language is a system of signs that express ideas.

```mermaid
flowchart TD
    S[Sentence] --> NP[Noun phrase]
    S --> VP[Verb phrase]
    VP --> V[Verb]
    VP --> O[Object]
```

![[نمونه-درخت.png|360]]

## Semantics

"Every student read a book" has two readings. A formula inside a line: $\forall x \exists y\, R(x, y)$, and one on its own:

$$
H(X) = -\sum_{x \in X} p(x) \log_2 p(x)
$$

> [!note] Remember
> A box can hold **formatting** and a [link](https://example.com).

> [!example]- Answer (open to read)
> The scope of the quantifier is different in the two readings.
>
> > [!warning] Careful
> > Boxes can be inside each other.

> [!tip]+ Hint
> This box is open from the start.

> [!question]
> A box without a title shows the name of its kind.

#### Code and sound

```python
words = text.split()
print(len(words))
```

![[demo-waveform.png]]

## Links

A link to a text that does not exist yet becomes plain text: [[History of linguistics|the history]]. A full address becomes a link by itself: https://example.com

%%This note is only for the writer and is not shown on the site.%%

---

The end of the sample text.

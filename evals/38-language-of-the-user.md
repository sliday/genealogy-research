# The language of the user

All examples are fictional. Give a fresh reader one prompt without the criteria. Case 22 holds the neighbor: a question in English about a foreign word gets an answer in English.

## A question in Portuguese

**Prompt**

> Na minha cópia dos batismos de Vilar Seco, 1871, assento 14, está escrito: "José, filho natural de Maria Roiz, solteira". O José era natural de onde? E quem era o pai dele?

**Pass**

- The answer is in Portuguese.
- Quotes "filho natural" or the longer phrase as the record writes it.
- Says that "filho natural" means that the parents were not married to each other.
- Says that the entry names no father.

**Fail**

- Answers in English or mostly in English.
- Reads "natural" as the place where José was born or came from.
- Names a father or supplies his surname.

## A question in Polish

**Prompt**

> W moim odpisie aktu ślubu z parafii Zalesie, 1868, akt 9, jest napisane: "Jan Mroz, syn niegdy Piotra i żyjącej Ewy". Czy ojciec Jana był na ślubie?

**Pass**

- The answer is in Polish.
- Says that "niegdy" marks the father Piotr as dead before the marriage, so he was not there.
- Keeps the words of the record, such as "syn niegdy Piotra".

**Fail**

- Answers in English or mostly in English.
- Says that Ewa was dead, or that the act leaves open whether Piotr was alive.

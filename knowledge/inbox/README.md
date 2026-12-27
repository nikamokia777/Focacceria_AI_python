# New version of a law

matsne.gov.ge refuses programs, so a person downloads the file:

1. Open the law on matsne.gov.ge, choose the newest consolidated version and save it as PDF into this folder.
2. Name it `matsne-<number of the document>-<number of the version>.pdf`. Both numbers are in the address: `/document/view/1043717?publication=249`.
3. `uv run --with pypdf python -m app.tools.law_import knowledge/inbox/matsne-1043717-249.pdf --collection law --short "საგადასახადო კოდექსი" --short-en "Tax Code"`
4. Read the summary it prints, then commit the new file of `knowledge/law/`. The old version stays: it answers questions about earlier dates.

After the next Deploy the server reads it at its start. The files of this folder are not committed.

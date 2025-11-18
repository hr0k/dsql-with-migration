# issue-list

一旦課題かもしれない所をべたっと書く所。パーキングロット。  
落ち着いたら github issue へ

## 課題事項

### migration lambda の関数サイズが migration ファイルが増えると肥大することで上限を迎える可能性への対処

邪道っぽいけどめちゃめちゃ省エネでやるなら Lambda を zip タイプから Image タイプにすると単純にデプロイサイズは増える。

S3 で migration ファイルを配置する方がいいのかも。

### mise タスクで--profile の引数を指定可能にする。

今の所 samconfig/下のファイルと.env ファイルに基づいてデプロイをする。

```bash
AWS_PROFILE=hoge-fuga mise deploy dev
```

で対処可能のため見送る。が柔軟性を強化したいなら引数追加していいかも。

### docker で posrgresql の DB を作るが Aurora DSQL と書き方が全然違うので使い物にならない。

一旦は後ほど削除するつもりだが一旦そのまま。

DSQL のエミュレートができる便利な状況になったらそれに乗り換えたいとは思う。

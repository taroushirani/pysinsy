英語歌詞の MusicXML の書き方
==============================

``extract_fullcontext_english()`` と ``extract_fullcontext_mixed()`` で変換できる
MusicXML の書き方をまとめる。挙動は ``mixed_lang_support`` ブランチで確認した。

準備
----

.. code::

   pip install -e ".[english]"   # g2p_en が入る

.. code:: python

   import pysinsy
   labels = pysinsy.extract_fullcontext_english("song.xml", overrides_path="my_overrides.tsv")
   labels = pysinsy.extract_fullcontext_mixed("song.xml")   # 日英混在

コマンドラインからは ``musicxml2lab`` (``python -m pysinsy`` も同じ) で
``.lab`` ファイルに書き出せる。中身は ``extract_fullcontext_mixed()`` の結果なので、
日本語だけ・英語だけの楽譜にも使える。

.. code::

   musicxml2lab song.musicxml                  # song.lab を書く
   musicxml2lab song.musicxml -o out.lab --overrides my_overrides.tsv
   musicxml2lab song.musicxml -o -             # 標準出力
   musicxml2lab scores/ -o labels/ [-r]        # ディレクトリ内の *.xml / *.musicxml を一括変換

既存の出力は ``-f`` を付けないと上書きしない。``-v`` で単語ごとの読みと問題点を標準エラーに出す。
変換できない楽譜があってもほかの楽譜は書き出し、終了コード 1 で終わる。

変換の流れ: ``<syllabic>`` で音符を単語にまとめる → 単語を g2p_en (または上書き辞書) で
ARPAbet にする → 母音の数で音節に分け、音符に 1 音節ずつ割り当てる。

基本の規則
----------

1 音符に 1 音節を書き、``<syllabic>`` で単語のつながりを示す。

.. code:: xml

   <note>
     <pitch><step>C</step><octave>4</octave></pitch>
     <duration>1</duration><type>quarter</type>
     <lyric number="1"><syllabic>begin</syllabic><text>hap</text></lyric>
   </note>
   <note>
     <pitch><step>D</step><octave>4</octave></pitch>
     <duration>1</duration><type>quarter</type>
     <lyric number="1"><syllabic>end</syllabic><text>py</text></lyric>
   </note>

- 1 音節の単語は ``single``、複数音節は ``begin`` (``middle`` …) ``end``。
  単語の綴りは各音符の歌詞をつなげたもの (``hap`` + ``py`` = ``happy``)。
- **単語の母音の数と音符の数は一致させる**。合わないと ``SyllableCountMismatchError``。
  例: ``beautiful`` を 1 音符に書くと失敗する (母音 3)。
- ``syllabic`` を付けない (``single`` 扱い) と別々の単語になる。
  ``hap`` / ``py`` を両方 ``single`` にすると ``py`` は ``P AY1`` になる。
- 大文字・句読点・アポストロフィはそのまま書いてよい (``Love,`` ``don't`` ``you!`` は変換できる)。
- 1 つの歌詞に空白を入れない (``I love`` は 1 単語扱いで失敗)。
  ハイフン付きの複合語 (``well-known``) は g2p が誤るので音節ごとに分ける。
- 子音の多い単語 (``stand`` → ``S T AE1 N D``) はそのまま 1 音符でよい。

メリスマ(1 音節を複数の音符で伸ばす)
--------------------------------------

**歌詞の無い音符は使わない**。英語でも日本語でも ``xx`` という音素になる
(``<slur>`` や ``<extend/>`` を付けても同じ)。``ー`` は日本語の音符の後でしか使えない。

- 同じ音高: ``<tie>``/``<tied>`` でつなぐ。音素は繰り返されない。
- 違う音高: 単語を音符の数に分けて書き、上書き辞書で母音を繰り返す。

  .. code:: xml

     <lyric number="1"><syllabic>begin</syllabic><text>lo</text></lyric>  <!-- C4 -->
     <lyric number="1"><syllabic>end</syllabic><text>ove</text></lyric>   <!-- D4 -->

  .. code::

     loove	L AH1 . AH1 V

  → ``L AH1 AH1 V``。

上書き辞書 (overrides)
----------------------

g2p_en の読みを直す、または音節の切り方を決めるときに使う。

.. code::

   # 単語<TAB>音節1 . 音節2 . ...   (音素は空白区切り、強勢の数字を付ける)
   beautiful	B Y UW1 . T AH0 . F AH0 L
   lover	L AH1 . V ER0

- 単語は小文字で照合する (歌詞を全部つなげた綴り)。
- 音節の数は、その単語の音符の数と一致させる。
- 同梱の既定値 (``the`` ``a`` ``an``) の上に、``overrides_path`` の内容が優先される。

同じ綴りで読みが違う音節
------------------------

1 曲の中で同じ綴りの音節が違う読みになっても、そのまま書いてよい
(例: ``lo-ver`` の ``lo`` = ``L AH1`` と ``lo-cal`` の ``lo`` = ``L OW1``)。
辞書は歌詞の綴りを見出しにするので、読みごとに仮の綴り (``lo_2``) を割り当て、
楽譜の写しで該当する音符の歌詞を書き換えてから変換する。ラベルは綴りを手で変えた場合と同じになる。

楽譜の音符と sinsy が読んだ音符を突き合わせられないとき (休符に歌詞がある、など) は
``DictionaryConflictError`` になる。片方の綴りを変える (大文字にするなど。g2p は大文字小文字を区別しない)。

休符・息継ぎ・テンポ
--------------------

- 曲は休符で始めて休符で終える (ラベルは必ず ``pau`` で始まって終わる)。
- 息継ぎは ``<articulations><breath-mark/></articulations>`` を付ける。

  - 音符に付ける → その後に ``br`` ``pau``
  - 休符に付ける → ``pau`` ``br``

- テンポは ``<sound tempo="..."/>`` で書く。無いと 100 bpm 扱いになる。

MuseScore で書くときの注意
--------------------------

MuseScore 4 を前提にする。3 で書いた楽譜も同じ注意で変換できる。

以下はどれも **例外にならず、ラベルが黙っておかしくなる**。変換時に
``[WARN] Lyric in unknown language`` が出たら、その音符は ``xx`` になっている。

歌詞の入力 (Ctrl+L)

- 音節の区切りは ``-``、単語の区切りは Space で次の音符へ進む。これで ``<syllabic>`` が正しく付く。
- メリスマの延長線 ``_`` は使わない。延ばした先の音符は歌詞なしになり ``xx`` になる。
  上の「メリスマ」の書き方 (タイ、または音節を分けて上書き辞書) にする。
- 1 つの音符の中に空白やハイフンを入れる操作 (Ctrl+Space、Ctrl+- など) は使わない。
- アポストロフィは半角の ``'`` で書く。曲がった ``’`` は g2p が読み違える
  (``don’t`` → ``D AA1 N T``、``don't`` → ``D OW1 N T``)。
- 英字は半角で書く。IME の全角英字 (``ｌｏｖｅ``) は日英混在で日本語扱いになり ``xx`` になる。
- 歌詞は 1 番 (verse 1) だけにする。2 番があると sinsy は 2 番を使う。

楽譜

- 歌のパートだけを書き出す。伴奏などのパートがあると、その音符も後ろにつながる。
- 歌は voice 1 だけで単音で書く。和音にすると重ねた音が ``xx`` として後ろに並ぶ。装飾音符は無視される。
- テンポ記号をパレットから必ず置く (非表示でよい)。置かないと ``<sound tempo>`` が出ず 100 bpm 扱いになる。
- 息継ぎは「ブレスと間」パレットのブレス記号。MuseScore 4 は ``<breath-mark>comma</breath-mark>``、
  3 は ``<breath-mark/>`` で書き出すが、どちらも ``br`` になる。カエスーラは息継ぎにならない。
- 同じ音高で伸ばすときはタイ (T)。スラー (S) は効かない。

書き出し

- ファイル → 書き出し → MusicXML で、**非圧縮 (.musicxml)** を選ぶ。

確認
  変換する前に下の「楽譜のチェック」を通す。上の注意点の大半は警告として出る。

楽譜のチェック (詳細出力)
--------------------------

単語ごとの読みとその出所、楽譜の問題点を小節番号付きで一覧にする。

.. code::

   python -m pysinsy.english song.musicxml --overrides my_overrides.tsv [--mixed]

.. code::

   measure  word      source    syllables
   1        beau-ti   g2p       B OW1 . T IY0
   2        lo-ver    override  L AH1 . V ER0
   4        gizmo     g2p       ERROR (see below)

   WARNING measure 2: Note without a lyric; it becomes the phoneme 'xx'. ...
   ERROR   measure 4: The word 'gizmo' is sung on 1 note(s), but g2p reads it as G IH1 Z M OW2, with 2 vowel(s). ...
   1 error(s), 1 warning(s)

- ``source``: ``override`` (``--overrides`` のファイル)、``default`` (同梱の既定値)、``g2p``。
- ERROR は変換が失敗する原因。WARNING は変換は通るがラベルが黙っておかしくなる箇所
  (歌詞なしの音符・和音・voice 2 以降・2 番の歌詞・小節からあふれた音符・曲がったアポストロフィ・
  全角英字・テンポ記号なし・複数パート)。
- エラーがあると終了コード 1。``--problems-only`` で単語の表を省く。
- ``--overrides-template out.tsv`` (``-`` で標準出力) で、g2p で読んだ単語を上書き辞書の形式で書き出す。
  失敗した単語は ``# gizmo<TAB>G IH1 Z M OW2<TAB># needs 1 syllable(s)`` とコメントで出るので、
  直してコメントを外し、上書き辞書に足す。

Python からは ``check_score()`` / ``format_report()``、または変換時に ``verbose=True``
(同じ一覧を標準エラーに出す)。変換時の例外メッセージにも小節番号が付く。

.. code:: python

   labels = pysinsy.extract_fullcontext_english("song.musicxml", overrides_path="my_overrides.tsv", verbose=True)

作業の流れ: MuseScore で書き出す → チェック → ERROR は上書き辞書か楽譜、WARNING は楽譜を直す →
ERROR と WARNING が無くなるまで繰り返す → 変換。g2p の読み違いはエラーにならないので、
単語の表の ``g2p`` の行は目で確かめる。

日英混在 (``extract_fullcontext_mixed``)
----------------------------------------

- 英字を含み、かな・漢字・全角文字を含まない歌詞が英語、それ以外は日本語。
- 英語の単語 (``begin`` 〜 ``end``) の途中に日本語の音符を挟めない (``WordGroupingError``)。
- 英語の音符の後の ``ー`` は ``xx`` になる。英語のメリスマは上の方法で書く。
- 日本語だけの楽譜は ``extract_fullcontext()`` と同じラベルになる。

出力ラベル
----------

- 音素は ARPAbet で、強勢の数字が付いたまま (``AY1``)。
- 言語は a4/b4/c4 に ``ENG`` (日本語の音節は ``JPN``)。
- 話者 ID は書かれない。必要なら変換後に埋め込む。

音素を直接指定したいとき
------------------------

注釈付きの音素列があるデータ (GTSinger など) では、g2p を通さずに
音符ごとの仮の歌詞と一時辞書を作り、``Sinsy.setLanguages("e", dic_dir)`` を直接呼ぶ。
例は nnsvs の ``recipes/gtsinger_en/dev-48k-world/local/gtsinger2lab.py``。

# digesta-windows

- 関連: [TODO.md](TODO.md)・[IDEAS.md](IDEAS.md)・[CHANGELOG.md](CHANGELOG.md)・[PROGRESS.md](PROGRESS.md)

tell-k/digesta を Windows で動くよう改変した Agent Skill(`skills/digesta-windows/`)。`~/.claude/skills/digesta-windows` はここへのジャンクション。

## 約束

- 公開リポジトリ。個人環境の値(パス・キーの読み方・エージェント名・社名・会議名など)は `skills/digesta-windows/LOCAL.md`(git 管理外)だけに書く。commit 前に `git grep` で個人情報が入っていないか確かめる。
- upstream は tell-k/digesta(remote `upstream`)。元の著作権表示と README.upstream*.md は消さない。
- `scripts/transcribe-file.py` は whispering 側(`DIGESTA_TRANSCRIBE_FILE`)の写し。どちらかを直したら、もう一方にもそろえる。

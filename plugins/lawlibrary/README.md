# lawlibrary (plugin)

The Claude Code and Cowork packaging of [lawlibrary](https://github.com/codearranger/lawlibrary):
a law library for agents, with verbatim primary law and court records filed by jurisdiction.

What the plugin holds:

| Path | What |
|---|---|
| `skills/law-library/` | The skill that walks an agent through a lookup |
| `library/` | The jurisdiction tree: records, courts and verbatim text |
| `index/` | The generated index |

`library/` and `index/` are links to the repository's own directories. They are copied in when
the plugin is installed from the lawlibrary marketplace.

Start with `library/README.md`, the reading guide. It describes the format in full and does not
depend on this plugin: any agent that can read files can use the library the same way.

> **NOT LEGAL ADVICE.** The library holds snapshots of primary-source text. Check the official
> source named in each document before relying on it.

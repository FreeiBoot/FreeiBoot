# Milestone 1 source review

Reviewed all 25 changed paths in `3706916bd295b72c287c8bd4d9f8c91b7f4a9e26` against upstream `9c5d488`. The reconstructed Git tree matched GitHub's tree ID, `08d631d0e508188bf2be7265e16e1f4f9c676e54`. GitHub returned no Copilot comments, posted reviews, inline threads or conversation comments on the draft when checked. [Draft PR](https://github.com/FreeiBoot/FreeiBoot/pull/1)

## Findings to resolve before hardware work

| Priority | Finding |
| --- | --- |
| High | **YAFTL can erase still-referenced control blocks.** The replacement search accepts one or two replacements, publishes a mixed set of old and new blocks, then erases all three old blocks. A failed context write is also ignored. Select a complete replacement set and publish successfully before retiring any block. Test partial selection and write failure using a mock backend. [yaftl.c](../ftl-yaftl/yaftl.c#L648) |
| High | **VSVFL indexes a packed bitmap with a block number.** The replacement path uses `bbt[_ce][pBlock]`, while the bitmap is allocated in bytes and neighboring operations use `block / 8`. Validate the translated block and use a consistent byte and bit calculation. Two callers ignore errors from the replacement routine and can continue updating context after failure. [vsvfl.c](../vfl-vsvfl/vsvfl.c#L501) |
| High | **The HFS catalog reader trusts the Unicode length before the new comparator runs.** It reads the full declared name into a fixed-size key without checking the 255-code-unit bound or the key length. Read and allocation failures also need explicit cleanup. Keep the packed-safe comparator and validate the on-disk input in the reader. [catalog.c](../hfs/catalog.c#L197) |
| High | **NAND special-page reads trust page geometry and on-page payload length.** A fixed 16-byte signature fixes the pointer-size comparison. The subsequent payload copy is capped by destination capacity only. It also needs the actual source-page limit, a minimum header size, and an allocation check. Confirm the full-width signatures against representative synthetic format fixtures. [nand.c](../nand.c#L83) |
| High | **LwVM parsing still trusts metadata used for allocation and shifts.** The new name buffer is bounded and terminated. The enclosing parser still needs checked partition counts, media size, allocation results, and shift bounds before using chunk maps. [bdev.c](../bdev.c#L115) |
| Medium | **The host image converter trusts offsets from its input ELF.** It reads program headers and copies segment data without using the input-size argument to bound either operation, considers non-load headers, and falls back to copying the input verbatim on conversion failure. Validate ELF and segment ranges before allocating or copying and distinguish an invalid ELF from an explicitly supported raw input. The build script checks the outputs of the current converter. [mk8900image.c](../mk8900image/mk8900image.c#L14) |
| Medium | **MCU input handling still lacks an unambiguous byte-read contract.** The framing change keeps the type separate from the payload, but the read routine uses an eight-bit error sentinel and the receiver skips zero bytes. Review length and CRC handling for valid zero bytes and large frames. The task entry also has a different signature from `TaskRoutineFunction` and is given a local argument address. [mcu.c](../plat-a4/mcu.c#L103) |

## Compiler and build-system follow-up

| Current setting | Replacement or decision |
| --- | --- |
| `-fcommon` on `aTV2G` | Give shared globals a single definition and declare them `extern` in headers. For example, the LwVM state has tentative definitions in `includes/bdev.h`. Use a no-common link and a symbol audit to catch the rest. |
| `-fno-delete-null-pointer-checks` on `aTV2G` | The flag was added for the legacy low-memory write, which is now excluded from this target. Audit any remaining intentional zero-address use and compare ARM output before dropping or narrowing the flag. |
| `-Wno-error=unused-but-set-variable` on `aTV2G` | Fix genuine ignored results first. For example, `mtd_prepare()` discards its callback's result and increments its prepare count anyway. Remove throwaway values and then restore the normal warning policy. |
| `-fgnu89-inline` on `aTV2G` | Modernize internal helpers to `static inline` and provide an explicit out-of-line definition for external helpers where required. Verify symbol coverage before changing the flag. |
| `-ffreestanding` and `-mcpu=cortex-a8` | These describe the target. Keep the freestanding model and record the ARM/Thumb and float ABI expectations in linker and disassembly checks. |
| `-Wno-error=implicit-function-declaration` and `-no-pie` in the host converter | Audit and declare the legacy interfaces using the correct prototypes. Use a cloned host environment so converter options do not leak to other SCons host tools. Keep non-PIE scoped to that program until the bundled libraries are replaced with a verified PIE-compatible build. |
| Duplicate `-nostdlib` and shell-parsed Git revision | Keep one `-nostdlib` driver flag. Replace the three-command version pipeline with a checked Git argument vector and preserve the existing embedded revision format. A pipeline failure can currently leave an empty version. |

## File-by-file review

| Changed file | Assessment |
| --- | --- |
| `actions.c` | The Apple TV 2G guard excludes the old boot-data write and fails before file loading. Other console boot errors still map to success, matching the prior console behavior. Audit error propagation separately. |
| `bdev.c` | The bounded ASCII extraction removes the fixed-field overread and guarantees a terminator. Chunk metadata still needs validation. |
| `ftl-yaftl/l2v.c` | Removing the stray semicolon restores the intended zero-span panic. Exercise normal walks and corrupt entries with fixtures. |
| `ftl-yaftl/yaftl.c` | The explicit free-block comparison and partition-handle check make their predicates valid. The partial-set commit and retirement path remains a high-priority issue. |
| `hfs/catalog.c` | Uses the packed-safe comparator interface. The reader needs bounds before allocating or reading key data. |
| `hfs/fastunicodecompare.c` | Packed string access avoids an aligned `uint16_t*` assumption and keeps the existing case-folding loop. Verify populated, empty and ignorable-character names. |
| `includes/actions.h` | The legacy function declarations use the same target guard as their definitions. |
| `includes/error.h` | `ENOTSUP` adds a distinct firmware error without renumbering existing values. Keep the firmware error definitions isolated from host errno headers. |
| `includes/hfs/hfsplus.h` | The changed comparator signature matches its definition and the only in-tree caller. |
| `includes/openiboot.h` | Fixed-width task state matches assembly. The four-byte packed event placement needs ARM code-generation checks for 64-bit accesses and assertions for every assembly-consumed offset and alignment. |
| `includes/util.h` | The panic implementations end in an infinite loop, consistent with the new declarations. Compiler control-flow changes should be considered when auditing callers. |
| `malloc.c` | The void casts affect statement-only hooks. `PREACTION` retains its status. The backing `sbrk` still has no bounded RAM range or checked arithmetic. |
| `mk8900image/SConscript` | The host flags are workaround candidates and currently mutate shared `henv`. The pinned x86-64 build uses the tracked static archives. |
| `nand.c` | The comparison now uses the 16 covered bytes. Review source bounds, allocation and format assumptions as above. |
| `plat-a4/aTV2G.SConscript` | The Cortex-A8 flags apply to compile and link. The retained compatibility flags need one-at-a-time removal checks. |
| `plat-a4/clcd.c` | The three LUT walks are bounded by the table length. The 720p initialization short-circuit still prevents the Apple TV display path from reaching these writes. |
| `plat-a4/includes/cdma.h` | Descriptor alignment matches the addressed word. Assertions protect the stride and field offset. Confirm the DMA mapping and cache contract offline. |
| `plat-a4/includes/h2fmi.h` | The declaration and implementation now use `AESKeyLen` consistently, including with short enums. |
| `plat-a4/mcu.c` | Payload indexing no longer uses the type field as an array. The transport, CRC and task contracts remain incomplete. |
| `scons/ARMEnvironment.SConscript` | Membership checks suit modern SCons. The linker command still has the duplicated driver flag. |
| `scons/Doxygen.SConscript` | Snapshotting dictionary items and decoding bytes fix the Python 3 issues. The optional docs target still needs its own smoke test. |
| `scons/Git.SConscript` | Decoding produces a text macro. The Git command still depends on a shell pipeline and implicit output formatting. |
| `scons/Module.SConscript` | Explicit exports replace dynamic `locals()` updates. Recheck debug and template variants when CI expands beyond `aTV2G`. |
| `stb_image.c` | Braces clarify the macro-generated loop bodies while preserving the original switch breaks. Decoder input bounds remain a separate audit. |
| `vfl-vsvfl/vsvfl.c` | Checked translations avoid using uninitialized block numbers. Layout assertions protect the packed on-disk offsets. Fix bitmap indexing and propagate replacement failures before considering runtime use. |

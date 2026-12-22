# OpenSSF Secure Coding Guide for Python: rule index

Source: <https://github.com/ossf/python-secure-coding-guide> (MIT, OpenSSF Best Practices
Working Group). Each rule has a README with a non-compliant example, one or more
compliant solutions, an automated-detection table, and related CWE entries. Read the full
rule before applying a fix in an unfamiliar area.

Link pattern: `https://github.com/ossf/python-secure-coding-guide/blob/main/<section>/<id>/README.md`

## 01 Introduction

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0040](https://github.com/ossf/python-secure-coding-guide/blob/main/01_introduction/pyscg-0040/README.md) | Use Process Isolation for Trust Zones | Create isolated trust zones at the operating system level; code handling untrusted input runs with the least privilege. |
| [pyscg-0041](https://github.com/ossf/python-secure-coding-guide/blob/main/01_introduction/pyscg-0041/README.md) | Externalize Configuration and Secrets | Never hard-code passwords, tokens, keys, or backend addresses; make them replaceable at runtime. |
| [pyscg-0042](https://github.com/ossf/python-secure-coding-guide/blob/main/01_introduction/pyscg-0042/README.md) | Ensure Correct Operator Precedence | Expressions that read and write the same object must not depend on evaluation order; use parentheses and split statements. |
| [pyscg-0055](https://github.com/ossf/python-secure-coding-guide/blob/main/01_introduction/pyscg-0055/README.md) | Determine Access on Server Side | Roles and permissions are decided server side, never from client-supplied data. |

## 02 Encoding and strings

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0043](https://github.com/ossf/python-secure-coding-guide/blob/main/02_encoding_and_strings/pyscg-0043/README.md) | Specify Locale Explicitly | Do not depend on the environment locale; set it or use locale-independent functions. |
| [pyscg-0044](https://github.com/ossf/python-secure-coding-guide/blob/main/02_encoding_and_strings/pyscg-0044/README.md) | Canonicalize Input Before Validating | Normalize (`unicodedata.normalize`, `Path.resolve`) before validating, so `../../etc/passwd` and lookalike characters cannot slip past checks. |
| [pyscg-0045](https://github.com/ossf/python-secure-coding-guide/blob/main/02_encoding_and_strings/pyscg-0045/README.md) | Enforce Consistent Encoding | Decode to `str` once at the boundary with an explicit encoding, validate, then encode once on output. |

## 03 Numbers

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0001](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0001/README.md) | Control Numeric Precision | Use `int` or `decimal` where precision matters; `float` has about 15 to 17 significant digits. |
| [pyscg-0002](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0002/README.md) | Guard Fixed-Width Numbers Against Overflow | `int` never overflows, but `ctypes`, `struct`, `numpy`, and `array` types do; check ranges. |
| [pyscg-0003](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0003/README.md) | Use Arithmetic Over Bitwise Operations | Do not mix bit shifts with arithmetic; write the math. |
| [pyscg-0004](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0004/README.md) | Use Integer Loop Counters | Loop counters are `int`, never `float`. |
| [pyscg-0005](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0005/README.md) | Specify Rounding for Numeric Conversions | Choose rounding explicitly (`math.floor`, `round`, `Decimal.quantize`) instead of relying on `int()` truncation. |
| [pyscg-0006](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0006/README.md) | Use an Appropriate Comparator for Numbers | Compare floats with `math.isclose`, decimals with `Decimal`, never as strings. |
| [pyscg-0007](https://github.com/ossf/python-secure-coding-guide/blob/main/03_numbers/pyscg-0007/README.md) | Use String Literals for Decimal Construction | `Decimal("0.1")`, not `Decimal(0.1)`. |

## 04 Neutralization

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0008](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0008/README.md) | Prevent Format String Injection (CWE-134) | The template passed to `.format()`, `%`, or `string.Template` is a static literal; user text goes in as an argument. `{0.__init__.__globals__[KEY]}` leaks globals otherwise. |
| [pyscg-0009](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0009/README.md) | Prevent OS Command Injection (CWE-78) | Prefer `pathlib`, `shutil`, `os` over shell commands; if subprocess is unavoidable, pass an argument list with `shell=False` and validate each argument. |
| [pyscg-0010](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0010/README.md) | Prevent SQL Injection (CWE-89) | Parameterized queries (`cursor.execute(sql, params)`); never `executescript()` or string-built SQL. |
| [pyscg-0011](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0011/README.md) | Prevent Type Confusion | Unpack external unsigned values into types that hold the whole range. |
| [pyscg-0012](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0012/README.md) | Extract Archives Safely (CWE-22, CWE-409) | Check member paths stay inside the target directory and bound total size before extracting ZIP or TAR; use `tarfile` filters on 3.12+. |
| [pyscg-0013](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0013/README.md) | Secure Search Paths | Do not let a less trusted party control `PYTHONPATH`, `sys.path`, or the working directory; run with `-I` when in doubt. |
| [pyscg-0023](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0023/README.md) | Secure Deserialization, including pickle (CWE-502) | Load only from trusted sources or with a safe loader (`json`, `yaml.safe_load`); never `pickle`, `marshal`, `shelve`, or `eval` on external data. |
| [pyscg-0047](https://github.com/ossf/python-secure-coding-guide/blob/main/04_neutralization/pyscg-0047/README.md) | Use Allow Lists Over Deny Lists | Validate against what is permitted; deny lists are always incomplete. |

## 05 Exception handling

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0014](https://github.com/ossf/python-secure-coding-guide/blob/main/05_exception_handling/pyscg-0014/README.md) | Use Specific Exception Types | Raise and catch specific exceptions; no bare `raise Exception(...)` for expected failures. |
| [pyscg-0015](https://github.com/ossf/python-secure-coding-guide/blob/main/05_exception_handling/pyscg-0015/README.md) | Handle Error Conditions | Catch and handle explicitly: respond, log, or recover. Nothing fails silently. |
| [pyscg-0016](https://github.com/ossf/python-secure-coding-guide/blob/main/05_exception_handling/pyscg-0016/README.md) | Propagate Exceptions and Preserve Context | Let exceptions bubble to the layer that can handle them; re-raise with `raise NewError(...) from err`. |
| [pyscg-0018](https://github.com/ossf/python-secure-coding-guide/blob/main/05_exception_handling/pyscg-0018/README.md) | Validate Numeric Data Beyond Type Checking | Handle `NaN`, `inf`, and out-of-range values, not only the type. |
| [pyscg-0028](https://github.com/ossf/python-secure-coding-guide/blob/main/05_exception_handling/pyscg-0028/README.md) | Preserve Exceptions in Finally Blocks | No `return`, `break`, or `continue` inside `finally`; they swallow the in-flight exception. |
| [pyscg-0052](https://github.com/ossf/python-secure-coding-guide/blob/main/05_exception_handling/pyscg-0052/README.md) | Ensure Cleanup on Exceptions | Restore state fully when an exception occurs; no half-written files or lingering locks. |

## 06 Logging

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0019](https://github.com/ossf/python-secure-coding-guide/blob/main/06_logging/pyscg-0019/README.md) | Exclude Sensitive Data From Logs | Never log passwords, tokens, or card numbers; anonymize personal data. |
| [pyscg-0020](https://github.com/ossf/python-secure-coding-guide/blob/main/06_logging/pyscg-0020/README.md) | Implement Informative Event Logging | Log security events (auth attempts, authorization failures, data access) with enough context for incident response. |
| [pyscg-0021](https://github.com/ossf/python-secure-coding-guide/blob/main/06_logging/pyscg-0021/README.md) | Exclude Developer Tools From the Final Product | Debug helpers and dev tooling ship in separate packages, not in the product. |
| [pyscg-0022](https://github.com/ossf/python-secure-coding-guide/blob/main/06_logging/pyscg-0022/README.md) | Neutralize Untrusted Data in Logs (CWE-117) | Strip or escape `\r`, `\n`, and control characters from external text before logging, so no forged entries. |
| [pyscg-0050](https://github.com/ossf/python-secure-coding-guide/blob/main/06_logging/pyscg-0050/README.md) | Sanitize Error Output to Prevent Information Disclosure | Users see a generic message and a correlation id; stack traces and internals go to the log only. |

## 07 Concurrency

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0024](https://github.com/ossf/python-secure-coding-guide/blob/main/07_concurrency/pyscg-0024/README.md) | Ensure Thread Pool Tasks Can Be Interrupted | Tasks check a stop signal so the pool can shut down gracefully. |
| [pyscg-0025](https://github.com/ossf/python-secure-coding-guide/blob/main/07_concurrency/pyscg-0025/README.md) | Configure Adequate Resource Pools | Bound the number of workers; unbounded pools are a denial-of-service path. |
| [pyscg-0026](https://github.com/ossf/python-secure-coding-guide/blob/main/07_concurrency/pyscg-0026/README.md) | Prevent Deadlocks | Tasks submitted to a pool must not wait on other tasks in the same pool. |
| [pyscg-0027](https://github.com/ossf/python-secure-coding-guide/blob/main/07_concurrency/pyscg-0027/README.md) | Prevent Race Conditions | Guard shared state with locks or use thread-safe structures. |
| [pyscg-0029](https://github.com/ossf/python-secure-coding-guide/blob/main/07_concurrency/pyscg-0029/README.md) | Reinitialize Reused Thread Objects | Thread-local or reused objects are reset per task. |
| [pyscg-0030](https://github.com/ossf/python-secure-coding-guide/blob/main/07_concurrency/pyscg-0030/README.md) | Ensure Thread Pool Tasks Do Not Fail Silently | Collect `Future.result()` or `exception()` so task failures are reported. |

## 08 Coding standards

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0031](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0031/README.md) | Use Copies When Modifying Iterables | Iterate over a copy when removing or adding during a loop. |
| [pyscg-0032](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0032/README.md) | Avoid Redefining Built-in Functions or Standard Library Identifiers | No variables named `id`, `list`, `type`, no modules named like stdlib ones. |
| [pyscg-0033](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0033/README.md) | Implement Comparisons by Value Rather Than Reference | `==` for values, `is` only for singletons such as `None`. |
| [pyscg-0034](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0034/README.md) | Check for None Values | Check `is None` before dereferencing optional results. |
| [pyscg-0035](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0035/README.md) | Complete Resource Cleanup | Temp files and handles are removed when the script ends, including on error. |
| [pyscg-0036](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0036/README.md) | Check Return Values | Inspect return values and status codes; do not assume success. |
| [pyscg-0037](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0037/README.md) | Presume Assertions May Be Disabled In Production | `assert` is for tests and invariants, never for input validation or access control. |
| [pyscg-0051](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0051/README.md) | Release Unused Resources | Close resources explicitly, preferably with `with`. |
| [pyscg-0053](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0053/README.md) | Ensure Functions Are Current and Not Deprecated | Replace deprecated stdlib APIs (`datetime.utcnow`, `cgi`, `imp`, PEP 594 removals). |
| [pyscg-0056](https://github.com/ossf/python-secure-coding-guide/blob/main/08_coding_standards/pyscg-0056/README.md) | Verify Downloaded Code Before Running It (CWE-494) | Check a digest or signature obtained out of band before executing anything downloaded. |

## 09 Cryptography

| Rule | Title | Rule in one line |
| --- | --- | --- |
| [pyscg-0038](https://github.com/ossf/python-secure-coding-guide/blob/main/09_cryptography/pyscg-0038/README.md) | Use Sufficiently Random Values (CWE-330) | `secrets` or `os.urandom` for tokens, keys, and nonces; `random` is not cryptographic. |

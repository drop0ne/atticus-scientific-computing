# R41 reference math runtime

REV-R41-001 concerns two Gaussian DKW statistics computed from the frozen R40 sample vectors. On the same binary64 argument the B03 Debian and Ubuntu math libraries returned adjacent values of erfc. Subtraction of the empirical step turned that into a 32 ULP difference in the reported statistic. The exact historical gate failed on Ubuntu. The B03 qualification emitter preserved the four R41 outputs that existed and returned failure for the missing required replay receipt. Its separate diagnostic frames recorded the failure operands and the full comparison matrix.

## Qualification contracts

| Contract | Scope |
| --- | --- |
| HISTORICAL_EXACT | Recompute the entire frozen study under a qualified Linux x86-64 reference runtime. Compare all 64 statistical records, their decisions, the downstream records and the 32 original result payloads. |
| NUMERICAL_ACCURACY | At the registered erfc input, independently enclose the mathematical value and compare its binary64 rounding with the two measured implementations. The B03 rational and MPFR results establish that the historical output is one ULP below correct rounding at this input. |
| PLATFORM_EQUIVALENCE | Deferred pending a separate registration and Manager review. |

The source lock selects a CPython release artifact and Debian runtime packages by byte length and SHA-256. Each fresh instance materializes the registered source and ELF file set and checks the complete runtime tree digest. The interpreter starts through its pinned loader with an explicit library path and isolated Python flags. The source checkout, host kernel and CPU remain separately identified. This runtime is a qualified reproduction candidate. R40 recorded its platform and glibc version, but its original statistical process did not record the loaded libm digest.

The identity gate runs inside the historical and active verifier processes before and after evaluation. It checks the interpreter, standard library, active ELF providers, mathematical function bindings and floating-point settings. The receipts record library paths, hashes and available ELF build IDs, the host and CPU characteristics and the invocation. The four supplemental checks retain their existing locked NumPy and SciPy environment. Reference runtime construction uses private temporary directories and requires no system package installation.

## Running the bounded experiment

Use a clean candidate checkout and the existing standard-GIL CPython 3.14.10 scientific environment with its locked supplemental packages. Create a new output directory outside the repository. Run the following from the repository root using that interpreter.

~~~sh
python -I -B tools/qualify_r41_reference.py --revision "$(git rev-parse HEAD)" --directory "$OUTPUT_DIRECTORY"
~~~

An optional `--cache` directory can retain pinned archives. Each build checks those bytes before extraction. Two distinct instance roots and child processes are required even when the downloads share that cache. The tests include changes to the fingerprint, the actual libm file and an original capture, plus substitution of the ordinary host interpreter. A refusal counts only when the intended guard identifies the alteration.

The numerical CI job emits its primary replay in the original A04 frames. The B04 frames carry the qualification record and the second complete replay. Command output, exit codes and original digests distinguish failures from missing evidence. B03 diagnostic frames continue to describe the native environment independently. The qualification record and readback inventory identify which revision executed. PR integration and finding closure require Manager review.

[Runtime input lock](../state/r41_reference_inputs.json) · [Process fingerprint](../state/r41_reference_fingerprint.json) · [Registered erfc diagnostic](../trials/r41_reference_erfc_control.json)

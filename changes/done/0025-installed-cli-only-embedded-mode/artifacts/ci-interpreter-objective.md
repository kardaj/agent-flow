# CI interpreter test isolation

Fix PR #5's failing `test_embedded_cli_prefers_python_311_over_python3` by making interpreter discovery independent of installed system Python versions. Preserve production interpreter selection and the existing assertions that Python 3.11 is selected over an older unversioned Python and invokes the embedded zipapp.

Before the fix, both CI runs on b3638e6 failed this assertion while 577 tests passed; formatting, lint, and types passed. The focused test passed locally. A disposable-project reproduction using the existing fake Python helper showed that adding a higher-priority `python3.12` executable to the searched PATH changes the output from the fake Python 3.11 invocation to actual status JSON and fails the existing assertion. This establishes that the test's system PATH entries permit host interpreter discovery. The fix restricts PATH to the fake interpreter directory and links only the required `sh` and `dirname` tools into it.

Verification: run the focused interpreter tests, the workflow test module, and the formatting, lint, and type checks. Apply the configured independent implementation review to this narrow objective. No production behavior changes, Git mutations, or external writes are in scope.

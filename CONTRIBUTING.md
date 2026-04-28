# Contributing to Please Backup

Thank you for taking the time to contribute! 🎉

## How to Contribute

### Reporting Bugs
Use the [Bug Report](.github/ISSUE_TEMPLATE/bug_report.md) template in the Issues tab.  
Include your OS, Python version, email provider, and the full terminal output.

### Requesting Features
Use the [Feature Request](.github/ISSUE_TEMPLATE/feature_request.md) template.

### Provider Compatibility
If you find a provider that doesn't work or needs special handling, open a [Provider Compatibility](.github/ISSUE_TEMPLATE/provider_compatibility.md) issue with your IMAP server details.

### Submitting a Pull Request

1. Fork the repository
2. Create a branch: `git checkout -b fix/your-fix-name`
3. Make your changes
4. Test on a real email account if possible
5. Commit: `git commit -m "fix: describe your fix"`
6. Push: `git push origin fix/your-fix-name`
7. Open a Pull Request using the template

## Code Style

- Follow the existing code style (PEP 8, snake_case)
- Add `# FIX:` comments when fixing a known issue
- Keep functions focused — if a function grows beyond ~50 lines, consider splitting
- Handle exceptions explicitly — no bare `except:` without a reason
- Use `getpass` for any password input, never `input()`
- Test with at least: Gmail, and one other provider

## What We Welcome

- ✅ Support for new email providers
- ✅ Bug fixes with clear reproduction steps
- ✅ Improved folder alias mappings (new languages)
- ✅ Performance improvements
- ✅ Better error messages
- ✅ Documentation improvements

## What to Avoid

- ❌ External library dependencies (stdlib only)
- ❌ Breaking changes to the backup folder structure
- ❌ Committing any real credentials or email data
- ❌ Changing the output format of summary files without versioning

## Questions?

Open an issue with the label `question` — happy to help!

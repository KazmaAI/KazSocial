# Where the guide failed (kept while building)

- Looked beyond the guide: which `value_type` does a setting with `choices` need? `value_type="choice"` passed
  the module check and `add_module` then refused "does not match its declared type". The guide names only
  `email`. Opened the validating function in src (another module's internals) for this one question.

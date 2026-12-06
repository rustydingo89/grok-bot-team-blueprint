"""offload: send cheap checks to a local model and/or the Grok API, side by side.

Three task types cover most routine "is this worth waking a big model for?" work:

* ``classify`` - put an email into one of a fixed set of labels
* ``changed``  - decide whether a watched page changed in a way that matters
* ``extract``  - pull named fields out of a document as JSON

With no API key and no local model, everything runs in mock mode.
"""

__version__ = "0.2.0"

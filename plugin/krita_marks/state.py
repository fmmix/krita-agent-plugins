"""What has to outlive a reload of the plugin's code. This file is never read again while Krita runs."""

dockers = []        # every panel shell Krita has made, one per window
timer = None        # the timer that looks for requests
memory = {}         # what a document is marking, by document name, for when the document cannot hold it itself

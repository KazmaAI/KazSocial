"""Run the module check with the Slack example's ``for_check`` removed, in this process only.

Why: that example supplies the config key ``settings``, which replaces the check's
stand-in reader for every module (STUCK.md). Nothing about this module is loosened.
"""

import runpy
import sys

from kazmax_slack_channel.adapters.channel import SlackChannel

del SlackChannel.for_check
sys.argv = ["kazmax.testing", "wacloud.network"]
runpy.run_module("kazmax.testing", run_name="__main__")

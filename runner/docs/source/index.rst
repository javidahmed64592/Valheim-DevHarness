|project_name| Documentation
==============================

Welcome to the |project_name| documentation!
DevHarness tests Valheim mods in the real game: it starts Valheim hidden in a throwaway test world, plays it with real key presses, and reports which of your checks passed. It's made for scripts and AI agents, and runs on Linux.

Start with :doc:`sessions`. Everything a check can do is in :class:`valheim_devharness.game.Game`.

.. toctree::
   :maxdepth: 2
   :caption: Guide

   sessions
   checks
   measuring
   players
   problems

API Reference
=============

Complete API documentation for all modules and functions.

.. autosummary::
   :toctree: _autosummary
   :recursive:
   :caption: API Reference

   valheim_devharness

Detailed Documentation
======================

.. toctree::
   :maxdepth: 3
   :caption: Software Maintenance Guide

   smg

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`

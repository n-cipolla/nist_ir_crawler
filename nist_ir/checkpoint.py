import os
from collections import deque
import pickle
from typing import Tuple
import json


class Checkpoint:
    """Manages checkpointing for the crawling process."""
    def __init__(self, checkpoint_dir: str):
        self.checkpoint_dir = checkpoint_dir
        os.makedirs(self.checkpoint_dir, exist_ok=True)
        self.crawler_checkpoint = os.path.join(self.checkpoint_dir, "crawler_state.pkl")
        self.hdf5_checkpoint = os.path.join(self.checkpoint_dir, "hdf5_progress.json")

    def save_crawler_state(self, visited: set, queue: deque, insert_count: int):
        """Save the crawler state to disk."""
        state = {
            'visited': visited,
            'queue': list(queue),
            'insert_count': insert_count
        }
        with open(self.crawler_checkpoint, 'wb') as f:
            pickle.dump(state, f)
        print(f"[Checkpoint] Crawler state saved: {len(visited)} visited, {len(queue)} in queue")

    def load_crawler_state(self) -> Tuple[set, deque, int]:
        """Load the crawler state from disk."""
        if not os.path.exists(self.crawler_checkpoint):
            return set(), deque(), 0

        with open(self.crawler_checkpoint, 'rb') as f:
            state = pickle.load(f)

        visited = state['visited']
        queue = deque(state['queue'])
        insert_count = state['insert_count']

        print(f"[Checkpoint] Crawler state loaded: {len(visited)} visited, {len(queue)} in queue")
        return visited, queue, insert_count

    def clear_crawler_state(self):
        """Clear the crawler checkpoint after completion."""
        if os.path.exists(self.crawler_checkpoint):
            os.remove(self.crawler_checkpoint)
            print("[Checkpoint] Crawler checkpoint cleared")

    def save_hdf5_progress(self, last_processed_index: int, total_processed: int):
        """Save HDF5 processing progress."""
        state = {
            'last_processed_index': last_processed_index,
            'total_processed': total_processed
        }
        with open(self.hdf5_checkpoint, 'w') as f:
            json.dump(state, f)

    def load_hdf5_progress(self) -> Tuple[int, int]:
        """Load HDF5 processing progress."""
        if not os.path.exists(self.hdf5_checkpoint):
            return 0, 0

        with open(self.hdf5_checkpoint, 'r') as f:
            state = json.load(f)

        last_index = state.get('last_processed_index', 0)
        total = state.get('total_processed', 0)
        print(f"[Checkpoint] HDF5 progress loaded: {total} molecules processed")
        return last_index, total

    def clear_hdf5_progress(self):
        """Clear the HDF5 checkpoint after completion."""
        if os.path.exists(self.hdf5_checkpoint):
            os.remove(self.hdf5_checkpoint)
            print("[Checkpoint] HDF5 checkpoint cleared")
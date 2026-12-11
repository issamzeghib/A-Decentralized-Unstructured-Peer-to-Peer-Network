# P2P File Sharing: A Decentralized Unstructured Peer-to-Peer Network

A Python project for sharing files between several peers **without a central server**. Searches use TTL-limited flooding, and files are downloaded directly from their owner with a SHA-256 integrity check.

## Features

- Every peer is both a **server and a client**.
- Local resource metadata repository in SQLite (register, list, update, delete).
- Flooding search with TTL and duplicate request detection.
- Sequential or parallel message forwarding, for comparison.
- Neighbor status monitoring (UP / DOWN) every 10 seconds.
- Optional discovery of new peers (`discover`).
- Command-line interface and graphical interface (Tkinter).
- Uses only the Python standard library.

## Project Structure

```
tpsys2/
├── peer.py          # Peer logic + command-line interface
├── gui.py           # Graphical interface (uses peer.py without modifying it)
├── config_P1.json   # Configuration of peer P1
├── config_P2.json   # Configuration of peer P2
├── config_P3.json   # Configuration of peer P3
├── share_P*/        # Shared files (created automatically)
├── down_P*/         # Downloaded files (created automatically)
└── P*.db            # Database of each peer (created automatically)
```

## Requirements

- Python 3
- Tkinter, for the graphical interface only. On Ubuntu / Debian:

```bash
sudo apt install python3-tk
```

## Configuration

Each peer has its own JSON file:

```json
{
  "id": "P2",
  "ip": "127.0.0.1",
  "port": 5002,
  "discover": false,
  "neighbors": {
    "P1": ["127.0.0.1", 5001],
    "P3": ["127.0.0.1", 5003]
  }
}
```

| Field | Meaning |
|---|---|
| `id` | Unique identifier of the peer |
| `ip` | Address sent to other peers so they can connect back |
| `port` | TCP port |
| `discover` | When `true`, the peer also adds its neighbors' neighbors on joining |
| `neighbors` | Known neighbors: `"id": ["ip", port]` |

The suggested topology is a line: `P1 <-> P2 <-> P3`

### Running on a single machine

Set **all** addresses in the three files to `127.0.0.1`.

> Note: the provided `config_P1.json` may contain local network addresses. Edit them to match your setup.

### Running on several machines

- Set `ip` to the real LAN address of each machine (not `127.0.0.1`).
- Put the real addresses of the neighbors in `neighbors`.
- Allow ports `5001` to `5003` through the firewall.

## Usage

Open three terminals in the project folder, one per peer:

```bash
python peer.py config_P1.json
python peer.py config_P2.json
python peer.py config_P3.json
```

Or use the graphical interface:

```bash
python gui.py config_P1.json
```

(On Linux you may need `python3` instead of `python`.)

Some labels and messages in the graphical interface are in Arabic.

## Command-Line Menu

| Number | Command | Description |
|---|---|---|
| 1 | Register | Register a file located in `share_<ID>/` |
| 2 | List | Show local resources |
| 3 | Neighbors | Show neighbors and their status |
| 4 | Search | Search by keyword with a given TTL |
| 5 | Download | Download a result of the last search by its number |
| 6 | Parallel on/off | Switch the forwarding mode |
| 7 | Delete | Remove a resource from the database (the file is kept) |
| 8 | Update | Change the title of a resource |
| 0 | Quit | Exit |

## Example

1. Put a file named `notes.txt` in `share_P3/`.
2. On P3, choose `1` and enter the title `notes`, the category `txt` and the filename `notes.txt`.
3. On P1, choose `4`, then the keyword `notes` and a TTL of `2`.
4. On P1, choose `5`, then the result number.
5. The file appears in `down_P1/`, with the message `Downloaded, integrity OK`.

## How It Works

### Search

```
P1 --SEARCH(ttl=2)--> P2 --SEARCH(ttl=1)--> P3
P1 <--SEARCH_RESULT-- P2
P1 <--SEARCH_RESULT------------------------ P3
```

1. The origin generates a `request_id` and sends `SEARCH` to its available neighbors.
2. A peer ignores a request it has already processed.
3. It decrements the TTL and replies **directly** to the origin with its local matches.
4. If `ttl > 0`, it forwards the request to its neighbors, except the sender.
5. The origin waits two seconds, then displays the results.

So `ttl=1` reaches only direct neighbors, while `ttl=2` reaches P3 from P1.

### Search Statistics

| Value | Meaning |
|---|---|
| `peers reached` | Number of peers that replied |
| `messages` | Number of `SEARCH` messages sent (replies not counted) |
| `resources` | Number of results, including local ones |
| `forward time` | Time the origin took to send the request to its neighbors |
| `last response` | Arrival time of the last reply |

## Protocol

JSON messages over TCP, one message per line, with a new connection for each request.

| Operation | Description |
|---|---|
| `JOIN` | Announce the peer to its neighbors |
| `PEER_LIST` | Reply with the list of known peers |
| `STATUS` | Check whether a neighbor is alive |
| `SEARCH` | Search request |
| `SEARCH_RESULT` | Search results |
| `GET` | File request: the reply is a header (status, size, SHA-256) followed by the file content |

`REGISTER` is a local operation and is never sent over the network.

## Known Limitations

- **Registering after deleting:** the resource ID is derived from the row count, so deleting a resource other than the last one and then registering a new one can produce a duplicate ID. This raises `UNIQUE constraint failed` and stops the command-line program.
- **Security:** there is no encryption or authentication, and filenames received from other peers are not validated. Use it on trusted networks only.
- Files are loaded entirely into memory, so very large files are not suitable.
- The search wait time is fixed (two seconds), and late replies are not displayed.

## Purpose

An educational lab project (TP) for learning about distributed systems and unstructured P2P networks.

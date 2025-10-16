# Installation
---
Tested on python 3.12
```
conda create -n ctdl python=3.12

pip install -r requirements.txt

conda activate ctdl
```

# Usage

1. Start the server.
```
python server.py
```

Server will continuously check for newly added jobs by client.

2. Client Commands

```
$ python client.py
usage: client.py [-h] {add,cookie,list,status} ...

Client CLI for Download Server

positional arguments:
  {add,cookie,list,status}
    add                 Add a new download job
    cookie              Set cookie for server
    list                List all jobs
    status              Check server status

options:
  -h, --help            show this help message and exit
```

## Commands
```
# Set cookies
$ python cookie --set <cookie string from cli-get extension>

# Add Job
$ python add --url <url_for_video> --date <date_in_mmddyyyy>

# Checking server status
$ python client.py status
🟢 Server status: STOPPED

# or

🟢 Server status: RUNNING

# List All jobs
$ python client.py list                                      
                                                                                       
📋 Current Jobs:                                              
➡️  Pending:
   url|date

✅ Completed:
   url|date
```


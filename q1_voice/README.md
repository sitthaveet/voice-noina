# Talk with the PrimeBOT Q1 in Thai

`q1_voice` gives the Q1 a real-time Thai conversation through GPT-Live (`gpt-live-1.2`), using the robot's own microphones and speaker. It shares the Live connection code in [`er_goto`](../er_goto/README.md) with Noina.

**This first version only listens and talks.** It gets no camera and no tools, so the AI cannot move the robot. It has not been run on a robot yet.

**While it runs, it streams the robot's microphone audio to OpenAI, including during silence.** The factory assistant is off for that time, so the robot answers once and not twice. It comes back on when the program ends.

## Where to run it

The Q1 Explorer Edition has only the Motion Control Board, and the SDK advises against running apps there because the board's resources are very limited. There are two options:

| Where | How | Note |
| --- | --- | --- |
| On the robot | `./tools/start_q1_voice.sh` | Simplest. It runs at low priority. Check the free CPU and memory first. |
| On an Ubuntu 22.04 computer on the robot's network | `./tools/start_q1_voice.sh --robot-ip 10.1.1.100` | Leaves the robot's board alone. That computer also needs internet access. |

Both need ROS 2 Humble, firmware 1.2.2.7 or later, and developer mode. Developer mode voids the warranty and turns off automatic obstacle avoidance, according to the SDK.

## Set up

1. Clone this repository and install the Python packages:

   ```bash
   git clone https://github.com/sitthaveet/voice-noina.git && cd voice-noina
   python3 -m pip install --user -r q1_voice/requirements.txt
   ```

2. Build the SDK's messages once, in the `qyro-q1-sdk` folder. Set `Q1_SDK` if that folder is not in your home folder.

   ```bash
   source /opt/ros/humble/setup.bash
   colcon build --packages-select aimdk_msgs
   export Q1_SDK=$PWD
   ```

3. Provide `OPENAI_API_KEY`, exported in the terminal or in `.env` (see `.env.example`).

4. Check the robot. This changes no setting and never prints the key.

   ```bash
   ./tools/check_q1.sh              # add 10.1.1.100 when you run it on another computer
   ```

## Talk

Run `./tools/start_q1_voice.sh`, wait for `GPT-Live is listening`, and speak. **Ctrl+C** ends the conversation.

| Option | Use |
| --- | --- |
| `--voice cedar` | Try another GPT-Live voice |
| `--half-duplex` | Close the microphone while the robot speaks. Use it if the robot answers its own voice. You can then no longer interrupt it. |
| `--restore` | Switch the factory assistant back on. Needed only if the program was killed or lost power. |

## If something fails

| Message | What to do |
| --- | --- |
| No microphone audio | Check developer mode and the firmware version. |
| Cannot open the Q1 speaker | Check that port 6001 is open with `./tools/check_q1.sh`. |
| WebRTC startup timeout | Allow outbound UDP to OpenAI, and use the package versions in `requirements.txt`. |

## Tests

The tests need no ROS, robot or API key:

```bash
PYTHONPATH=er_goto:q1_voice python3 -m pytest q1_voice/test
```

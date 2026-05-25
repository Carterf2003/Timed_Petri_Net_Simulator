import argparse
import json

class TimedPetriNet:
  def __init__(self, file_name):
    self.places, self.transitions = self.load_net(file_name)

    self.global_t = 0
    self.num_events = 0
    self.last_event_time = 0
    self.stats = {
      "buffer_empty": 0,
      "buffer_nonempty": 0,
      "server_busy": 0,

      "green": 0,
      "yellow": 0,
      "red": 0,

      "finished_count": 0,
      "wip_time_sum": 0
    }

    print(f"Initial State: {self.places}")
    

  def update_statistics(self, dt):

    buffer = next((p for p in self.places if p["name"] == "Buffer"), None)
    server_busy = next((p for p in self.places if p["name"] == "ServerBusy"), None)

    green = next((p for p in self.places if p["name"] == "Green"), None)
    yellow = next((p for p in self.places if p["name"] == "Yellow"), None)
    red = next((p for p in self.places if p["name"] == "Red"), None)

    finished = next((p for p in self.places if p["name"] == "FinishedGoods"), None)

    # Single Queue Model Stats
    if buffer:
      if buffer["tokens"] == 0:
        self.stats["buffer_empty"] += dt
      else:
        self.stats["buffer_nonempty"] += dt

    if server_busy:
      if server_busy["tokens"] > 0:
        self.stats["server_busy"] += dt

    # Traffic Light Model Stats
    if green and green["tokens"] > 0:
      self.stats["green"] += dt
    elif yellow and yellow["tokens"] > 0:
      self.stats["yellow"] += dt
    elif red and red["tokens"] > 0:
      self.stats["red"] += dt

    # Manufacturing Model Stats
    if finished:
      self.stats["finished_count"] = finished["tokens"]
    
    in_assembly = next((p for p in self.places if p["name"] == "InAssembly"), None)
    qc = next((p for p in self.places if p["name"] == "QualityCheck"), None)

    wip = 0
    if in_assembly:
        wip += in_assembly["tokens"]
    if qc:
        wip += qc["tokens"]

    # accumulate time-weighted WIP
    self.stats["wip_time_sum"] += wip * dt

  def load_net(self, file_name):
    with open(file_name, "r", encoding="utf-8") as file:
      petri_net_data = json.load(file)

    places = petri_net_data['places']
    for dict in places:
      dict["InitialTokens"] = dict["tokens"]

    transitions = petri_net_data['transitions']
    for dict in transitions:
      dict["ScheduledFiringTime"] = None

    return places, transitions

  def is_enabled(self, transition):
    inputs = transition["inputs"]
    for input in inputs:
      input_name = input["place"]
      input_weight = input["weight"]
      input_tokens = next((place["tokens"] for place in self.places if place["name"] == input_name), None)
      if input_tokens < input_weight:
        return False
    return True

  def schedule_enabled_transitions(self):
    for transition in self.transitions:
      if self.is_enabled(transition):
        if transition["ScheduledFiringTime"] == None:
          transition["ScheduledFiringTime"] = self.global_t + transition["delay"]
      else:
        transition["ScheduledFiringTime"] = None

  def step(self):
      # Step 1: Find soonest transition time
      valid_transitions = [t for t in self.transitions if t["ScheduledFiringTime"] is not None]
      min_time_transition = min(valid_transitions, key=lambda x: x["ScheduledFiringTime"])

      # Step 2: Advance gloabl_t to soonest transtion time
      self.global_t = min_time_transition["ScheduledFiringTime"]

      # Step 2.5: Update statistics
      dt = self.global_t - self.last_event_time
      self.update_statistics(dt)
      self.last_event_time = self.global_t

      # Step 3: Fire transitions
      for transition in self.transitions:
        if transition["ScheduledFiringTime"] == self.global_t:
          # Remove tokens from its input places according to the arc weights
          inputs = transition["inputs"]
          for input in inputs:
            input_name = input["place"]
            input_weight = input["weight"]
            input_place = next((place for place in self.places if place["name"] == input_name), None)
            input_place["tokens"] -= input_weight
          
          # Add tokens to the output
          outputs = transition["outputs"]
          for output in outputs:
            out_name = output["place"]
            out_weight = output["weight"]
            out_place = next((place for place in self.places if place["name"] == out_name), None)
            out_place["tokens"] += out_weight
          print(f"t= {self.global_t}: fired {transition['name']}; " + ", ".join(f"{place['name']}={place['tokens']}" for place in self.places))

          transition["ScheduledFiringTime"] = None

      # Step 4
      self.schedule_enabled_transitions()

      

  def run(self, max_firing_events=None, global_t_max = None):
    self.schedule_enabled_transitions()
    while(True):
        self.num_events += 1
        self.step()

        scheduled_transitions = [t for t in self.transitions if t["ScheduledFiringTime"] is not None]

        # Stop Conditions
        if not scheduled_transitions:
          stop_reason = "no scheduled transitions"
          break
        if self.global_t > global_t_max:
          stop_reason = "max amount of time"
          break
        if self.num_events > max_firing_events:
          stop_reason = "max amount of events"
          break
    print("Final State:")
    print(self.places)

    print("STOP REASON:", stop_reason)

    print("Statistics:")

    total_time = self.global_t if self.global_t > 0 else 1

    print("Queue:")
    print("  Buffer empty time:", self.stats["buffer_empty"])
    print("  Buffer nonempty time:", self.stats["buffer_nonempty"])
    print("  Server utilization:", self.stats["server_busy"] / total_time)

    print("Traffic Light:")
    print("  Green fraction:", self.stats["green"] / total_time)
    print("  Yellow fraction:", self.stats["yellow"] / total_time)
    print("  Red fraction:", self.stats["red"] / total_time)

    print("Custom Model:")
    print("  Finished goods:", self.stats["finished_count"])
    print("  Average WIP (InAssembly + QualityCheck):", self.stats["wip_time_sum"] / total_time)
    
    print(f"Final State: {self.places}")
    print(f"Stop Reason: {stop_reason}")
            
        
parser = argparse.ArgumentParser()

parser.add_argument("file_name", type = str)
parser.add_argument("--max-time", dest = "max_time", type = int, default = 50)
parser.add_argument("--max-events", dest = "max_events", type = int, default = 100)

args = parser.parse_args()

file_name = args.file_name
max_firing_events = args.max_events
global_t_max = args.max_time

petri_net = TimedPetriNet(file_name)
petri_net.run(max_firing_events, global_t_max)

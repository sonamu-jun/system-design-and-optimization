if 'reward_arena' in globals():
    _old_arena = globals().pop('reward_arena')
    _old_arena.stopped = True
    _old_arena.close()
    _old_arena.figure.clear()
    del _old_arena

import numpy as np

AGENT_HP, RIVAL_HP, STAMINA = 8, 10, 3
ACTIONS = ('Attack', 'Guard', 'Dodge')
ACTION_SPACES = ((0,), (0, 1), (0, 2), (0, 1, 2))
ACTION_LABELS = ('Attack', 'Attack + Guard', 'Attack + Dodge', 'Attack + Guard + Dodge')
epsilon = globals().get('epsilon', 0.2)
gamma = globals().get('gamma', 0.95)
episodes = globals().get('episodes', 10000)


def sample_threat(rng):
    # Opponent states are independent of the agent action-space selection.
    # Recovery / normal strike / heavy strike; heavy strikes penetrate Guard.
    value = rng.random()
    return 0 if value < .35 else 1 if value < .75 else 2


def transition(state, action, rewards, next_threat, hit_roll, dodge_roll):
    hp, enemy, energy, threat = state
    incoming = bool(threat > 0 and hit_roll < .85)
    blocked = bool(action == 1 and energy > 0 and threat == 1 and incoming)
    dodged = bool(action == 2 and energy > 0 and incoming and dodge_roll < .9)
    damage = (2 if threat == 0 else 1) if action == 0 and energy > 0 else int(action == 0 and dodge_roll < .2)
    injury = int(incoming and not blocked and not dodged) * (2 if threat == 2 else 1)
    hp, enemy = max(0, hp - injury), max(0, enemy - damage)
    energy = min(STAMINA, energy + 1) if action == 1 or (action == 2 and threat == 0) else max(0, energy - 1)
    done = hp == 0 or enemy == 0
    outcome = 'Lost' if hp == 0 else 'Won' if enemy == 0 else ''
    # Terminal outcome outweighs immediate hit rewards; energy has delayed value.
    reward = .25 * rewards[0] * damage - .5 * rewards[1] * injury - .1
    reward += 20 if outcome == 'Won' else -20 if outcome == 'Lost' else 0
    return (hp, enemy, energy, int(next_threat)), reward, done, damage, injury, outcome


def empty_q():
    return np.zeros((AGENT_HP + 1, RIVAL_HP + 1, STAMINA + 1, 3, len(ACTIONS)))


def greedy_action(q, state, allowed, rng):
    values = q[state][list(allowed)]
    best = np.flatnonzero(values == values.max())
    return allowed[int(rng.choice(best))]


def train_batches(rewards, allowed, seed=12, *, episodes, epsilon, gamma):
    if not isinstance(episodes, int) or episodes < 1:
        raise ValueError('episodes must be a positive integer')
    if not 0 <= epsilon <= 1 or not 0 <= gamma <= 1:
        raise ValueError('epsilon and gamma must be between 0 and 1')
    rng = np.random.default_rng(seed)
    q = empty_q()
    history = [evaluate(q, rewards, allowed)['win']]
    for episode in range(episodes):
        state = (AGENT_HP, RIVAL_HP, STAMINA, sample_threat(rng))
        while True:
            action = int(rng.choice(allowed)) if rng.random() < epsilon else greedy_action(q, state, allowed, rng)
            next_state, reward, done, _, _, outcome = transition(
                state, action, rewards, sample_threat(rng), rng.random(), rng.random())
            target = reward if done else reward + gamma * q[next_state][list(allowed)].max()
            q[state + (action,)] += .1 * (target - q[state + (action,)])
            state = next_state
            if done:
                break
        if (episode + 1) % 200 == 0 or episode + 1 == episodes:
            history.append(evaluate(q, rewards, allowed)['win'])
            yield episode + 1, q, np.asarray(history)


def train(rewards, allowed, seed=12, *, episodes, epsilon, gamma):
    for completed, q, history in train_batches(rewards, allowed, seed, episodes=episodes, epsilon=epsilon, gamma=gamma):
        pass
    return q, history


def rollout(q, rewards, allowed, seed):
    environment = np.random.default_rng(seed)
    policy = np.random.default_rng(seed + 10000)
    state = (AGENT_HP, RIVAL_HP, STAMINA, sample_threat(environment))
    trace = [dict(state=state, action=None, injury=0, outcome='', enemy_attack=False, blocked=False, dodged=False)]
    while True:
        action = greedy_action(q, state, allowed, policy)
        next_threat, hit_roll, dodge_roll = sample_threat(environment), environment.random(), environment.random()
        enemy_attack = bool(state[3] > 0 and hit_roll < .85)
        blocked = bool(action == 1 and state[2] > 0 and state[3] == 1 and enemy_attack)
        dodged = bool(action == 2 and state[2] > 0 and enemy_attack and dodge_roll < .9)
        state, reward, done, damage, injury, outcome = transition(state, action, rewards, next_threat, hit_roll, dodge_roll)
        trace.append(dict(state=state, action=action, reward=reward, damage=damage, injury=injury, outcome=outcome,
                          enemy_attack=enemy_attack, blocked=blocked, dodged=dodged))
        if done:
            return trace


def evaluate(q, rewards, allowed):
    wins = attacks = warnings = injuries = 0
    for seed in range(1000, 1100):
        trace = rollout(q, rewards, allowed, seed)
        wins += trace[-1]['outcome'] == 'Won'
        injuries += sum(frame['injury'] for frame in trace)
        for before, after in zip(trace, trace[1:]):
            warnings += bool(before['state'][3])
            attacks += int(before['state'][3] and after['action'] == 0)
    return dict(win=wins / 100, injury=injuries / 100, risk=attacks / max(1, warnings))

import os
import sys
import io
import matplotlib

STATIC = os.environ.get('RL_STATIC') == '1'
BROWSER = sys.platform == 'emscripten'
import matplotlib.pyplot as plt
from matplotlib.widgets import Slider, Button
from matplotlib.patches import Circle, Rectangle, Polygon, Ellipse
from IPython.display import Image, display

plt.rcParams.update({'font.size': 14.4, 'axes.spines.top': False,
                     'axes.spines.right': False, 'figure.facecolor': 'white'})

class LocalControl:
    def __init__(self, label, low=0, high=0, value=0, changed=None):
        self.name, self.valmin, self.valmax = label, low, high
        self.val = self.valinit = value
        self.active = True
        self.changed = changed

    def set_val(self, value):
        self.val = value
        if self.changed is not None:
            self.changed(value)

    def reset(self):
        self.set_val(self.valinit)

    def set_active(self, active):
        self.active = active

    def disconnect_events(self):
        self.changed = None


class RewardArena:
    def __init__(self):
        self.stopped = self.playing = self.syncing = self.training = False
        self.train_task = None
        self.completed = self.training_total = 0
        self.match = 0
        self.phase = 1.0
        self.pause = plt.pause
        self.space = 3
        self.actions_locked = False
        self.reference = self.untrained((4, 1))
        self.current = self.untrained((4, 1))
        self.play_task = None
        if BROWSER or STATIC:
            with plt.ioff():
                self.figure = plt.figure(figsize=(8, 8), dpi=80, facecolor='#f2f5fa')
        else:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            self.figure = Figure(figsize=(8, 8), dpi=80, facecolor='#f2f5fa')
            FigureCanvasAgg(self.figure)
        self.title = self.figure.text(.04, .97, '', va='top', fontsize=14.4)
        self.axes = [self.figure.add_axes([.03, .53, .45, .37]),
                     self.figure.add_axes([.52, .53, .45, .37])]
        self.scenes = [self.build_scene(ax) for ax in self.axes]
        self.chart_models = None
        self.chart = self.figure.add_axes([.12, .36, .82, .10])
        self.progress_track = Rectangle((.12,.48),.82,.012,transform=self.figure.transFigure,fc='#dce5ee',visible=False)
        self.progress_bar = Rectangle((.12,.48),0,.012,transform=self.figure.transFigure,fc='#078880',visible=False)
        self.figure.patches.extend([self.progress_track,self.progress_bar])
        self.progress_text = self.figure.text(.53,.502,'',ha='center',fontsize=12,visible=False)
        specs = [('Attack reward', 0, 6, 4), ('Damage cost', 0, 8, 1), ('Turn', 0, 1, 0), ('Episodes', 200, max(20000,episodes), episodes)]
        self.sliders = []
        self.control_callbacks = []
        for i, (label, low, high, value) in enumerate(specs):
            if not BROWSER and not STATIC:
                slider = LocalControl(label, low, high, value, self.changed)
            else:
                slider = Slider(self.figure.add_axes([.30, .27 - i * .047, .59, .025]),
                                label, low, high, valinit=value, valstep=200 if label == 'Episodes' else 1, valfmt='%0.0f', color='#078880')
                slider.drawon = False
                callback_id = slider.on_changed(self.changed)
                self.control_callbacks.append((slider, callback_id))
            self.sliders.append(slider)
        actions = [('Train', self.retrain), ('Play', self.play), ('Reset', self.reset), ('Stop', self.stop)]
        self.actions = actions
        self.buttons = []
        for i, (label, callback) in enumerate(actions):
            if not BROWSER and not STATIC:
                button = LocalControl(label)
            else:
                button = Button(self.figure.add_axes([.025 + i * .242, .025, .224, .055]),
                                label, color='#eef4f7', hovercolor='#d7e9e6')
                callback_id = button.on_clicked(callback)
                self.control_callbacks.append((button, callback_id))
            self.buttons.append(button)
        if BROWSER or STATIC:
            self.action_button = Button(self.figure.add_axes([.025,.082,.95,.038]),'Agent actions',color='#e3edf7')
            self.action_button.label.set_fontsize(13)
            callback_id = self.action_button.on_clicked(lambda event: self.choose_actions((self.space+1)%len(ACTION_SPACES)))
            self.control_callbacks.append((self.action_button,callback_id))
        self.traces()
        self.draw()

    def untrained(self, rewards):
        q = empty_q()
        allowed = ACTION_SPACES[self.space]
        return dict(q=q,rewards=tuple(rewards),allowed=allowed,history=np.array([evaluate(q,rewards,allowed)['win']]),episodes=0,
                    metrics=evaluate(q,rewards,allowed))

    def choose_actions(self, value):
        if self.actions_locked or self.playing or self.training or self.stopped:
            return
        self.space = int(value)
        self.reference = self.untrained(self.values())
        self.current = self.untrained(self.values())
        self.traces()
        self.set_turn(0)
        self.draw()

    def traces(self):
        self.matches = [rollout(model['q'],model['rewards'],model['allowed'],2000+self.match)
                        for model in (self.reference, self.current)]
        maximum = max(len(trace)-1 for trace in self.matches)
        self.sliders[2].valmax = maximum
        if hasattr(self.sliders[2],'ax'):
            self.sliders[2].ax.set_xlim(0,maximum)

    def changed(self, _=None):
        if not self.stopped and not self.syncing:
            self.draw()

    def values(self):
        return tuple(int(s.val) for s in self.sliders[:2])

    def set_turn(self, turn):
        self.syncing = True
        self.phase = 1.0
        self.sliders[2].set_val(turn)
        self.syncing = False

    def retrain(self, _=None):
        if self.stopped or self.playing or self.training:
            return
        total = int(self.sliders[3].val)
        if total < 1 or not 0 <= epsilon <= 1 or not 0 <= gamma <= 1:
            raise ValueError('Check episodes, epsilon and gamma')
        self.training = self.actions_locked = True
        self.completed, self.training_total = 0, total
        rewards, allowed = self.values(), ACTION_SPACES[self.space]
        batches = train_batches(rewards, allowed, episodes=total, epsilon=epsilon, gamma=gamma)
        self.set_controls_active(False)
        self.draw()
        if not BROWSER and not STATIC:
            import asyncio
            self.train_task = asyncio.get_running_loop().create_task(self.train_local(batches,rewards,allowed))
            return
        try:
            self.pause(.001)
            while not self.stopped:
                try:
                    completed, q, history = next(batches)
                except StopIteration:
                    break
                self.accept_batch(completed,q,history,rewards,allowed)
                self.pause(.001)
        finally:
            self.finish_training()

    def accept_batch(self, completed, q, history, rewards, allowed):
        self.completed = completed
        # Commit only completed batches; Stop preserves an honestly labelled partial policy.
        self.current = dict(q=q,rewards=tuple(rewards),allowed=allowed,history=history,episodes=completed)
        self.traces()
        self.set_turn(0)
        self.draw()

    def finish_training(self):
        self.training = False
        if not self.stopped:
            self.set_controls_active(True)
            self.draw()

    async def train_local(self, batches, rewards, allowed):
        import asyncio
        try:
            await asyncio.sleep(.01)
            while not self.stopped:
                try:
                    completed,q,history = next(batches)
                except StopIteration:
                    break
                self.accept_batch(completed,q,history,rewards,allowed)
                await asyncio.sleep(.01)
        finally:
            self.finish_training()

    def reset(self, _=None):
        if self.stopped or self.playing or self.training:
            return
        self.syncing = True
        for slider in self.sliders:
            slider.reset()
        self.syncing = False
        self.match = 0
        self.completed = self.training_total = 0
        self.space = 3
        self.actions_locked = False
        self.reference = self.untrained((4, 1))
        self.current = self.untrained((4, 1))
        self.traces()
        self.draw()

    def play(self, _=None):
        if self.stopped or self.playing or self.training:
            return
        self.playing = True
        self.set_controls_active(False)
        if not BROWSER and not STATIC:
            import asyncio
            self.play_task = asyncio.get_running_loop().create_task(self.play_local())
            return
        try:
            for turn in range(1, max(map(len, self.matches))):
                if self.stopped:
                    break
                self.set_turn(turn)
                for phase in (0.0, .45, .65, 1.0):
                    if self.stopped:
                        break
                    self.phase = phase
                    self.draw()
                    self.pause(.10 if phase < 1 else .18)
        finally:
            self.playing = False
            self.phase = 1.0
            if not self.stopped:
                self.set_controls_active(True)

    def start_local(self):
        from ipywidgets import Image as WidgetImage, IntSlider, Dropdown
        from ipywidgets import Button as WidgetButton, HBox, VBox, Layout
        self.local_syncing = False
        self.local_image = WidgetImage(format='png', layout=Layout(width='100%', max_width='640px', height='auto'))
        self.local_controls = []
        self.local_handlers = []
        for source in self.sliders:
            widget = IntSlider(value=int(source.val), min=int(source.valmin), max=int(source.valmax),
                               description=source.name, continuous_update=False, step=200 if source.name == 'Episodes' else 1,
                               style={'description_width':'110px'},
                               layout=Layout(width='100%', max_width='640px'))
            def change(event, source=source):
                if not self.local_syncing and not self.stopped and not self.playing and not self.training:
                    source.set_val(event['new'])
            widget.observe(change, names='value')
            self.local_controls.append(widget)
            self.local_handlers.append((widget, change))
        self.local_buttons = []
        for source, (label, callback) in zip(self.buttons, self.actions):
            widget = WidgetButton(description=label, layout=Layout(flex='1 1 90px', height='34px'))
            widget.on_click(callback)
            self.local_buttons.append(widget)
        self.local_row = HBox(self.local_buttons, layout=Layout(width='100%', flex_flow='row wrap'))
        self.local_action = Dropdown(options=[(label,i) for i,label in enumerate(ACTION_LABELS)],
                                     value=self.space,description='Agent actions',
                                     style={'description_width':'110px'},layout=Layout(width='100%',max_width='640px'))
        def action_changed(change):
            if not self.local_syncing:
                self.choose_actions(change['new'])
        self.local_action.observe(action_changed,names='value')
        self.local_handlers.append((self.local_action,action_changed))
        self.local_output = VBox([self.local_image, self.local_action, *self.local_controls, self.local_row],
                                 layout=Layout(width='100%', max_width='640px'))
        self.refresh_local()
        display(self.local_output)

    def refresh_local(self):
        if not hasattr(self, 'local_image'):
            return
        from matplotlib.transforms import Bbox
        image = io.BytesIO()
        self.figure.savefig(image, format='png', dpi=80,
                            bbox_inches=Bbox.from_extents(0, 8*.29, 8, 8))
        self.local_image.value = image.getvalue()
        self.local_syncing = True
        try:
            for widget, source in zip(self.local_controls, self.sliders):
                if widget.value > source.valmax:
                    widget.value = int(source.valmax)
                widget.max = int(source.valmax)
                widget.value = int(source.val)
        finally:
            self.local_syncing = False

    def set_controls_active(self, active):
        for control in self.sliders + self.buttons[:-1]:
            control.set_active(active)
        for widget in getattr(self, 'local_controls', []) + getattr(self, 'local_buttons', [])[:-1]:
            widget.disabled = not active
        if hasattr(self,'local_action'):
            self.local_action.disabled = not active or self.actions_locked
        if hasattr(self,'action_button'):
            self.action_button.set_active(active and not self.actions_locked)

    async def play_local(self):
        import asyncio
        try:
            for turn in range(1, max(map(len, self.matches))):
                if self.stopped:
                    break
                self.set_turn(turn)
                for phase in (0.0, .45, .65, 1.0):
                    if self.stopped:
                        break
                    self.phase = phase
                    self.draw()
                    await asyncio.sleep(.10 if phase < 1 else .18)
        finally:
            self.playing = False
            self.phase = 1.0
            if not self.stopped:
                self.set_controls_active(True)

    def build_scene(self, ax):
        ax.set(xlim=(0,10),ylim=(0,8))
        ax.axis('off')
        ax.add_patch(Rectangle((0,0),10,7.1,fc='#101a2b',zorder=0))
        ax.add_patch(Polygon([(0,1.8),(5,2.8),(10,1.8),(10,0),(0,0)],fc='#1d3047',zorder=0))
        for x in [0,2,4,6,8,10]:
            ax.plot([5,x],[2.1,.1],color='#2d4960',lw=.7,zorder=1)
        ax.plot([.35,9.65],[1.8,1.8],color='#4a8190',lw=2)
        for x in [.6,9.4]:
            ax.add_patch(Rectangle((x-.13,2.0),.26,3.5,fc='#273b52'))
            ax.plot([x,x],[3.4,5.3],color='#48d6d6',alpha=.6,lw=2)
        scene={'axis':ax}
        scene['name']=ax.text(.15,7.55,'',color='#243746',weight='bold',va='center')
        scene['health']=[]
        for x,color in [(.45,'#47e4c0'),(5.35,'#ff956e')]:
            ax.add_patch(Rectangle((x,6.25),4.2,.32,fc='#304055'))
            trail=Rectangle((x,6.25),4.2,.32,fc='#ffe0ad',alpha=.8);ax.add_patch(trail)
            bar=Rectangle((x,6.25),4.2,.32,fc=color);ax.add_patch(bar)
            ax.plot([x,x+4.2],[6.60,6.60],color=color,alpha=.5,lw=1)
            scene['health'].append((bar,trail))
        scene['stamina']=Rectangle((.45,5.98),4.2,.07,fc='#70bfff',alpha=.8)
        ax.add_patch(scene['stamina'])
        scene['fighters']=[]
        for color in ['#65d7ff','#ff9e76']:
            halo=Ellipse((0,3.2),1.6,2.7,fc=color,alpha=.055,zorder=2);ax.add_patch(halo)
            shadow=Ellipse((0,1.68),1.8,.20,fc='#050c18',alpha=.8);ax.add_patch(shadow)
            head=Circle((0,0),.25,fc='#101a2b',ec=color,lw=2.8,zorder=5);ax.add_patch(head)
            body,=ax.plot([],[],color=color,lw=3.5,solid_capstyle='round',zorder=4)
            arms,=ax.plot([],[],color=color,lw=3.2,solid_capstyle='round',zorder=4)
            sword_glow,=ax.plot([],[],color=color,lw=7,alpha=.2,zorder=5)
            sword,=ax.plot([],[],color='#e6f5ff',lw=2.4,zorder=6)
            shield=Polygon([(0,0)]*5,fc='#317ca3',ec='#c1f5ff',alpha=.75,lw=2,zorder=6);ax.add_patch(shield)
            slash,=ax.plot([],[],color=color,lw=4,alpha=.65,zorder=6)
            spark,=ax.plot([],[],color='#ffe2a3',lw=2,zorder=8)
            ring=Ellipse((0,0),.2,.2,fill=False,ec='#e8f8ff',lw=2,zorder=7);ax.add_patch(ring)
            scene['fighters'].append(dict(halo=halo,shadow=shadow,head=head,body=body,arms=arms,
                sword=sword,sword_glow=sword_glow,shield=shield,slash=slash,spark=spark,ring=ring))
        return scene

    def pose(self, fighter, x, direction, action, phase, hurt, dead, blocked=False, incoming=False):
        impact=max(0.,np.sin(np.pi*phase))
        x+=direction*(.92*impact if action==0 else -.65*impact if action==2 else 0)
        x-=direction*.30*hurt*impact
        lean=direction*(.35*impact if action==0 else -.25 if action in (1,2) else 0)
        low=.22 if action==1 else .55*impact if action==2 else 0
        fall=.65 if dead and phase>=.65 else 0
        head=(x+lean-direction*fall,3.8-low-fall)
        fighter['head'].center=head
        fighter['head'].set_alpha(.45 if dead else 1)
        fighter['shadow'].center=(x,1.68)
        fighter['halo'].center=(x,3.05)
        fighter['halo'].set_alpha(.14 if incoming else .04)
        fighter['body'].set_data([head[0],x,x-.42,x,x+.45],[head[1]-.25,2.6-low-fall,1.82,2.6-low-fall,1.82])
        hand=x+direction*(.35+impact*.8 if action==0 else .45)
        hy=3.18+(.60*(1-phase) if action==0 else .1)-low-fall
        fighter['arms'].set_data([x-direction*.35,x+lean,hand],[2.8-low-fall,3.25-low-fall,hy])
        if action==0:
            xx=[hand,hand+direction*(.85+.65*impact)]
            yy=[hy,hy+.65*(1-phase)]
        else:
            xx,yy=[],[]
        for key in ['sword','sword_glow']:
            fighter[key].set_data(xx,yy)
        fighter['shield'].set_visible(action==1 and not dead)
        sx=x+direction*.55
        fighter['shield'].set_xy([(sx,3.65),(sx+.37,3.42),(sx+.27,2.65),(sx,2.4),(sx-.37,3.42)])
        fighter['shield'].set_facecolor('#b4f4ff' if blocked and .4<phase<.9 else '#317ca3')
        if action==0 and .35<phase<.9:
            theta=np.linspace(-.8,.8,10)
            fighter['slash'].set_data(x+direction*(.7+1.25*np.cos(theta)),3.1+np.sin(theta))
        else:
            fighter['slash'].set_data([],[])
        effect=(hurt or blocked) and .4<phase<1
        fighter['ring'].set_visible(effect)
        if effect:
            ex=x+direction*.65 if blocked else x
            radius=.25+phase*.5
            fighter['ring'].center=(ex,3.1)
            fighter['ring'].width=fighter['ring'].height=radius*2
            angles=np.arange(8)*np.pi/4+.25
            xx=[];yy=[]
            for angle in angles:
                xx.extend([ex+radius*np.cos(angle),ex+(radius+.32)*np.cos(angle),np.nan])
                yy.extend([3.1+radius*np.sin(angle),3.1+(radius+.32)*np.sin(angle),np.nan])
            fighter['spark'].set_data(xx,yy)
        else:
            fighter['spark'].set_data([],[])

    def draw(self):
        visible = self.training_total > 0
        self.progress_track.set_visible(visible)
        self.progress_bar.set_visible(visible)
        self.progress_text.set_visible(visible)
        if visible:
            self.progress_bar.set_width(.82*self.completed/self.training_total)
            label = 'Stopped' if self.stopped else 'Training' if self.training else 'Complete'
            self.progress_text.set_text(f'{label}: {self.completed:,} / {self.training_total:,}')
        turn=int(self.sliders[2].val)
        pending=self.values()!=self.current['rewards']
        status='Stopped' if self.stopped else 'Training' if self.training else 'Select actions and press Train' if not self.current['episodes'] else 'Rewards changed: press Train' if pending else 'Trained'
        self.title.set_text(f'REWARD ARENA  |  {status}\nTurn {turn}')
        for scene,model,trace,name in zip(self.scenes,(self.reference,self.current),self.matches,('REFERENCE','CURRENT')):
            index=min(turn,len(trace)-1)
            frame,previous=trace[index],trace[max(0,index-1)]
            phase=self.phase if turn<len(trace) else 1.
            hp,enemy,energy,threat=frame['state']
            stage='Untrained' if not model['episodes'] else f"{model['episodes']:,} episodes"
            scene['name'].set_text(f'{name} / {stage}')
            for (bar,trail),health,before,maximum in zip(scene['health'],(hp,enemy),previous['state'][:2],(AGENT_HP,RIVAL_HP)):
                progress=np.clip((phase-.4)/.25,0,1)
                shown=before+(health-before)*progress
                bar.set_width(4.2*shown/maximum)
                trail.set_width(4.2*(before+(health-before)*phase)/maximum)
            scene['stamina'].set_width(4.2*energy/STAMINA)
            action=frame['action']
            active_threat=previous['state'][3] if index and phase<1 else threat
            self.pose(scene['fighters'][0],2.65,1,action,phase,frame['injury'],hp==0,frame.get('blocked',False))
            scene['fighters'][0]['shield'].set_alpha(.8 if previous['state'][2]>0 else .15)
            self.pose(scene['fighters'][1],7.35,-1,0 if frame['enemy_attack'] else None,phase,frame.get('damage',0)>0,enemy==0,incoming=active_threat)
            scene['fighters'][1]['sword'].set_color('#ff586d' if active_threat==2 else '#e6f5ff')
            shake=.045*np.sin(phase*45) if .4<phase<.9 and (frame['injury'] or frame.get('damage',0)>0) else 0
            scene['axis'].set_xlim(-shake,10-shake)
        models=(id(self.reference),id(self.current),int(self.sliders[3].val))
        if models!=self.chart_models:
            self.chart.clear()
            self.chart.set_facecolor('#f2f5fa')
            for model,color in [(self.reference,'#94a3b8'),(self.current,'#078880')]:
                if len(model['history']):
                    ends=np.minimum(np.arange(len(model['history']))*200,model['episodes'])
                    self.chart.plot(ends,model['history'],color=color,lw=2,marker='o',markersize=3)
            limit=max(int(self.sliders[3].val),self.reference['episodes'],self.current['episodes'])
            self.chart.set(xlim=(0,limit),ylim=(0,1),yticks=[0,1],xticks=[0,limit])
            self.chart.set_ylabel('Win rate',fontsize=14.4)
            self.chart.set_xlabel('Episodes',fontsize=14.4,labelpad=1)
            if not self.current['episodes'] and not self.reference['episodes']:
                self.chart.text(.5,.5,'Evaluation: 100 matches',ha='center',va='center',transform=self.chart.transAxes,color='#64748b')
            self.chart.tick_params(labelsize=12)
            self.chart_models=models
        if hasattr(self,'action_button'):
            self.action_button.label.set_text('Agent actions: '+ACTION_LABELS[self.space]+(' (locked)' if self.actions_locked else ''))
            disabled=self.actions_locked or self.playing or self.training or self.stopped
            self.action_button.set_active(not disabled)
            self.action_button.label.set_color('#94a3b8' if disabled else '#243746')
        if hasattr(self,'local_action'):
            self.local_syncing=True
            self.local_action.value=self.space
            self.local_syncing=False
            self.local_action.disabled=self.actions_locked or self.playing or self.training or self.stopped
        if hasattr(self,'local_image'):
            self.refresh_local()
        else:
            self.figure.canvas.draw_idle()

    def stop(self, _=None):
        if self.stopped:
            return
        self.stopped = True
        self.set_controls_active(False)
        self.buttons[-1].set_active(False)
        for widget in getattr(self, 'local_buttons', []):
            widget.disabled = True
        if self.train_task is not None and not self.train_task.done():
            self.train_task.cancel()
        if self.play_task is not None and not self.play_task.done():
            self.play_task.cancel()
        self.draw()

    def close(self):
        self.stopped = True
        if self.train_task is not None and not self.train_task.done():
            self.train_task.cancel()
        if self.play_task is not None and not self.play_task.done():
            self.play_task.cancel()
        for widget, handler in getattr(self, 'local_handlers', []):
            widget.unobserve(handler, names='value')
        for widget, (_, callback) in zip(getattr(self, 'local_buttons', []), self.actions):
            widget.on_click(callback, remove=True)
        for widget in [*getattr(self, 'local_controls', []), *getattr(self, 'local_buttons', [])]:
            widget.close()
        for name in ['local_image', 'local_row', 'local_output', 'local_action']:
            if hasattr(self, name):
                getattr(self, name).close()
        for control, callback_id in self.control_callbacks:
            control.disconnect(callback_id)
        self.control_callbacks.clear()
        if hasattr(self,'action_button'):
            self.action_button.disconnect_events()
        for control in self.sliders + self.buttons:
            control.set_active(False)
            control.disconnect_events()
        for registry in [self.figure.canvas.callbacks, *[axis.callbacks for axis in self.figure.axes]]:
            callback_ids = {cid for callbacks in registry.callbacks.values() for cid in callbacks}
            for callback_id in callback_ids:
                registry.disconnect(callback_id)
        self.figure.clear()
        self.scenes.clear()
        self.axes.clear()
        self.actions.clear()
        self.sliders.clear()
        self.buttons.clear()
        for name in ['local_handlers', 'local_controls', 'local_buttons']:
            if hasattr(self, name):
                getattr(self, name).clear()
        plt.close(self.figure)

reward_arena = RewardArena()
if STATIC:
    buffer = io.BytesIO()
    reward_arena.figure.savefig(buffer, format='png', dpi=160)
    display(Image(data=buffer.getvalue(), width=640))
    plt.close(reward_arena.figure)
elif BROWSER:
    plt.figure(reward_arena.figure.number)
    reward_arena.figure.canvas.draw()
    plt.show(block=False)
    print('Reward Arena ready.')
else:
    reward_arena.start_local()

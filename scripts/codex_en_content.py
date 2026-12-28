"""English Player Article content for GC-950 generator (DE source: Master Docs)."""

from __future__ import annotations

# codex_id -> section -> str | list
CODEX_EN_SECTIONS: dict[str, dict[str, object]] = {
    "genesis_ark": {
        "title": "Genesis Ark",
        "quick_help": "Your homeworld is your capital. Develop it first.",
        "summary": "The **Genesis Ark** is your homeworld and the capital of your empire. Everything starts here.",
        "why": "Its development stage decides how many colonies you can have and which places you discover.",
        "how_it_works": (
            "- Build mines, energy and storage.\n"
            "- Build the **Research Lab** and start researching.\n"
            "- Build the **Orbital Shipyard** for your first ships.\n"
            "- Raise the development stage by building, researching and flying.\n"
            "- At stage 5 you can plan your first colony."
        ),
        "commander_tips": [
            "A higher development stage opens new places every 5 stages.",
            "Always keep the building queue and research busy.",
            "The colony ship is also called Genesis Ark. That one is only for settling.",
        ],
        "faq": [
            {
                "q": "What is my first goal?",
                "a": "Stable production, ongoing research and development stage 5.",
            },
            {
                "q": "Can I lose my homeworld?",
                "a": "No. It cannot be destroyed or deleted. Resources and ships on it can still be attacked.",
            },
        ],
        "discord_summary": (
            "**Genesis Ark**\n"
            "\n"
            "The **Genesis Ark** is your homeworld and the capital of your empire. Everything starts here."
        ),
    },
    "planet_scope": {
        "title": "Active Planet",
        "quick_help": "Choose at the top which planet you control. Buildings and storage belong to it.",
        "summary": "You always control one **active planet**. Buildings, ships, defense and storage belong to this planet.",
        "why": "If you know which planet is active, you build and pay in the right place.",
        "how_it_works": (
            "- Choose the planet in the bar at the top.\n"
            "- Now you see its resources, buildings and ships.\n"
            "- Research applies to all planets, but is paid by the active one.\n"
            "- The other planets keep working in the background."
        ),
        "commander_tips": [
            "Look at the planet name before every upgrade.",
            "Collect resources on the planet that is to pay for your next research.",
            "Fleets start from the active planet.",
        ],
        "faq": [
            {
                "q": "Why do my resources change when I switch?",
                "a": "Every planet has its own storage.",
            },
            {
                "q": "Can I delete a colony?",
                "a": "Yes, but not the homeworld. Everything on the colony is lost.",
            },
        ],
        "discord_summary": (
            "**Active Planet**\n"
            "\n"
            "You always control one **active planet**. Buildings, ships, defense and storage belong to this planet."
        ),
    },
    "buildings": {
        "title": "Buildings",
        "quick_help": "Upgrade mines, energy and storage on each planet, then the lab and the shipyard.",
        "summary": "**Buildings** produce resources, store them and unlock research, ships and defense. Every planet has its own.",
        "why": "Without mines and power nothing else moves forward.",
        "how_it_works": (
            "- First build the **Ferronite Mine**, the **Crytite Extractor** and the **Solar Collector Field**.\n"
            "- Keep enough energy in supply. If it runs short, all mines slow down.\n"
            "- Then add the **Research Lab** and the **Command Center**.\n"
            "- The **Command Center** at level 2 unlocks the **Orbital Shipyard**. The shipyard at level 2 unlocks the **Defense Factory**.\n"
            "- Expand your storage before it is full.\n"
            "- You can line up several jobs. They are built one after the other."
        ),
        "commander_tips": [
            "Sort out energy first, then raise the mines.",
            "Upgrade storage in time. When it is full, production stops.",
            "Before you go offline, start a long job.",
            "Fill the whole queue, not just the first slot.",
        ],
        "faq": [
            {
                "q": "Why is my production dropping?",
                "a": "Usually energy is short or the storage is full.",
            },
            {
                "q": "Where do I build the shipyard?",
                "a": "On the planet your fleets should start from.",
            },
        ],
        "discord_summary": (
            "**Buildings**\n"
            "\n"
            "**Buildings** produce resources, store them and unlock research, ships and defense. Every planet has its own."
        ),
    },
    "research": {
        "title": "Research",
        "quick_help": "Start technologies under **Research**. They work on all planets.",
        "summary": "**Research** improves your whole empire: more production, faster building, stronger ships and more fleets.",
        "why": "One research helps all your planets at once.",
        "how_it_works": (
            "- Build the **Research Lab**.\n"
            "- Select the planet that is to pay and open **Research**.\n"
            "- Start a technology. Some need other research or a higher lab first.\n"
            "- At first you can line up two. A lab at level 30, 40 and 50 gives you more slots.\n"
            "- Research runs one after the other."
        ),
        "commander_tips": [
            "Always keep a research running.",
            "Upgrade the lab on one planet as high as possible, the highest one counts.",
            "**Hyperspace Navigation** brings more fleets and is needed for new colonies.",
        ],
        "faq": [
            {
                "q": "Why can't I start something?",
                "a": "The lab level, another research or resources on the active planet are missing.",
            },
            {
                "q": "What is planet research?",
                "a": "It works only on one planet and is found under **Planet Evolution**.",
            },
        ],
        "discord_summary": (
            "**Research**\n"
            "\n"
            "**Research** improves your whole empire: more production, faster building, stronger ships and more fleets."
        ),
    },
    "resources": {
        "title": "Resources",
        "quick_help": "Mines produce **Ferronite**, **Crytite** and **Fuel cells**. They need energy and storage space.",
        "summary": "You need three resources: **Ferronite**, **Crytite** and **Fuel cells**. In addition, **Aetherion** is the energy that runs your mines.",
        "why": "With them you pay for buildings, research, ships and flights.",
        "how_it_works": (
            "- The **Ferronite Mine** and the **Crytite Extractor** produce the basic resources.\n"
            "- The **Fuel Cell Plant** produces fuel for your fleets.\n"
            "- The **Solar Collector Field** supplies energy. If it is short, every mine produces less.\n"
            "- Each planet has its own storage. When it is full, production stops.\n"
            "- Storage buildings and **Storage Technology** make more room."
        ),
        "commander_tips": [
            "Build energy before you raise the mines.",
            "Check your storage before you go offline for long.",
            "The planet's position and climate change how much it produces.",
        ],
        "faq": [
            {
                "q": "Why is my production at zero?",
                "a": "Either the storage is full or there is no energy.",
            },
            {
                "q": "Do other planets share my storage?",
                "a": "No. Every planet has its own. You move resources with fleets.",
            },
        ],
        "discord_summary": (
            "**Resources**\n"
            "\n"
            "You need three resources: **Ferronite**, **Crytite** and **Fuel cells**. In addition, **Aetherion** is the energy that runs your mines."
        ),
    },
    "trader": {
        "title": "Trader Hub",
        "quick_help": "Swap resources in the **Trader Hub** or sell old ships to the **Scrap Dealer**.",
        "summary": "In the **Trader Hub** you swap one resource for another and sell ships you no longer need.",
        "why": "When one resource is missing, you can go on without waiting.",
        "how_it_works": (
            "- Select the planet that has the resources.\n"
            "- Open **Trader Hub** and go to **Resource Exchange**.\n"
            "- Choose what you give and what you want, then swap.\n"
            "- There is a daily limit for your whole empire. It grows with your production.\n"
            "- At the **Scrap Dealer** you sell ships and get back 50 to 75 percent of their cost."
        ),
        "commander_tips": [
            "Use the swap when one storage overflows and the other is empty.",
            "Save the daily limit for a big upgrade.",
        ],
        "faq": [
            {
                "q": "Why can't I swap any more?",
                "a": "You have reached today's limit. It is free again the next day.",
            },
        ],
        "discord_summary": (
            "**Trader Hub**\n"
            "\n"
            "In the **Trader Hub** you swap one resource for another and sell ships you no longer need."
        ),
    },
    "planet_evolution": {
        "title": "Planet Evolution",
        "quick_help": "Raise your planet's development stage and unlock bonuses.",
        "summary": "With **Planet Evolution** every planet develops its own character. Building, researching and flying raise its development stage.",
        "why": "Higher stages unlock bonuses, a specialization and new places.",
        "how_it_works": (
            "- Select a planet and open **Planet Evolution**.\n"
            "- From stage 3 you learn more about the planet's DNA.\n"
            "- From stage 5 you can set a policy.\n"
            "- From stage 8 you choose a specialization. The choice is permanent.\n"
            "- Planet research works only on this planet.\n"
            "- The highest stage is 30."
        ),
        "commander_tips": [
            "Bring your homeworld to stage 5 first, then you can expand.",
            "Choose the specialization that suits the DNA.",
            "Every building you finish gives the planet experience.",
        ],
        "faq": [
            {
                "q": "Why are my planets different?",
                "a": "Each has its own DNA with strengths and weaknesses.",
            },
            {
                "q": "What is planet research?",
                "a": "Research for just one planet. The normal **Research** applies to your whole empire.",
            },
        ],
        "discord_summary": (
            "**Planet Evolution**\n"
            "\n"
            "With **Planet Evolution** every planet develops its own character. Building, researching and flying raise its development stage."
        ),
    },
    "ascension": {
        "title": "Ascension",
        "quick_help": "From development stage 15 a planet can take a permanent ascension.",
        "summary": "**Ascension** is a big final step for a planet that is far developed. It costs a lot and gives lasting bonuses.",
        "why": "You make one of your best planets stronger for good.",
        "how_it_works": (
            "- Bring the planet to development stage 15.\n"
            "- Open **Planet Evolution** and look at the ascensions.\n"
            "- Meet the listed conditions and save the resources.\n"
            "- Start the ascension and wait until it is finished."
        ),
        "commander_tips": [
            "Read all bonuses first, you can only choose one.",
            "Save up in good time, the costs are high.",
        ],
        "faq": [
            {
                "q": "Can every planet ascend?",
                "a": "Yes, any planet that meets the conditions. Each planet can do it only once.",
            },
        ],
        "discord_summary": (
            "**Ascension**\n"
            "\n"
            "**Ascension** is a big final step for a planet that is far developed. It costs a lot and gives lasting bonuses."
        ),
    },
    "expansion": {
        "title": "Expansion",
        "quick_help": "Send the colony ship **Genesis Ark** with **Colonize** and build up a new world.",
        "summary": "**Expansion** means settling new planets. A new world starts as a small outpost and becomes a full colony.",
        "why": "Every colony brings more resources and more room for fleets and research.",
        "how_it_works": (
            "- Bring your homeworld to development stage 5 and research **Interstellar Expansion**.\n"
            "- Build the colony ship **Genesis Ark** in the **Orbital Shipyard**.\n"
            "- Send it with **Colonize** to a free slot or a world on the map.\n"
            "- On a world from the map, build the **Command Center**, the **Solar Collector Field** and the **Deep-Space Radar Array**. The outpost then becomes a colony.\n"
            "- Every 5 more development stages of the homeworld allow another colony, up to six. **Imperial Mandates** open up more later.\n"
            "- Before you settle the next one, all your colonies must have reached development stage 15."
        ),
        "commander_tips": [
            "The colony ship has the same name as your homeworld: Genesis Ark. The ship is used up when you settle.",
            "Build up one colony properly before you plan the next.",
            "An outpost can only have a few kinds of buildings.",
        ],
        "faq": [
            {
                "q": "Why is my new world not a colony yet?",
                "a": "It still lacks the Command Center, the Solar Collector Field or the Deep-Space Radar Array.",
            },
            {
                "q": "Why can't I found another colony?",
                "a": "Your homeworld's stage or **Interstellar Expansion** is too low, or a colony is below development stage 15.",
            },
        ],
        "discord_summary": (
            "**Expansion**\n"
            "\n"
            "**Expansion** means settling new planets. A new world starts as a small outpost and becomes a full colony."
        ),
    },
    "galaxy": {
        "title": "Galaxy",
        "quick_help": "Find neighbours, free planets and targets in the **Galaxy**.",
        "summary": "The **Galaxy** shows where planets, players and targets are. There is a world map and a view of single star systems.",
        "why": "Here you find neighbours, free places and loot.",
        "how_it_works": (
            "- Open **Galaxy**. The **World map** shows your empire and special places.\n"
            "- Switch to **System** to see the 15 planet slots of a star system.\n"
            "- Click a target to spy, attack or send transports.\n"
            "- Free slots can be settled. Slot 16 is for expeditions."
        ),
        "commander_tips": [
            "Look around your neighbourhood regularly.",
            "Note where debris fields and asteroids appear.",
            "Short distances save time and fuel.",
        ],
        "faq": [
            {
                "q": "What is the difference between the world map and System?",
                "a": "The world map shows your empire and special worlds. System shows every slot of a star system.",
            },
            {
                "q": "Where do I send expeditions?",
                "a": "To slot 16 of a system or to a special world on the world map.",
            },
        ],
        "discord_summary": (
            "**Galaxy**\n"
            "\n"
            "The **Galaxy** shows where planets, players and targets are. There is a world map and a view of single star systems."
        ),
    },
    "fleet": {
        "title": "Fleet",
        "quick_help": "Choose ships, target and mission under **Fleet** and launch.",
        "summary": "With your **Fleet** you carry goods, explore, settle and attack. Ships always belong to one planet and start from there.",
        "why": "Without ships there are no new colonies, no expeditions and no loot.",
        "how_it_works": (
            "- Build ships in the **Orbital Shipyard**.\n"
            "- Open **Fleet** and choose ships, target and mission.\n"
            "- Check flight time and fuel, then launch.\n"
            "- You start with three fleets at the same time. **Hyperspace Navigation** gives you more.\n"
            "- When a fleet returns, its ships and cargo are back on the planet it started from."
        ),
        "commander_tips": [
            "Select the right starting planet first.",
            "Research **Hyperspace Navigation** early for more fleets.",
            "Always keep some fuel cells in reserve.",
        ],
        "faq": [
            {
                "q": "Why can't I launch a fleet?",
                "a": "Ships, fuel, a free fleet slot or a suitable target are missing.",
            },
            {
                "q": "Where do I see my flying fleets?",
                "a": "Under **Overview** and **Fleet**, for all planets together.",
            },
        ],
        "discord_summary": (
            "**Fleet**\n"
            "\n"
            "With your **Fleet** you carry goods, explore, settle and attack. Ships always belong to one planet and start from there."
        ),
    },
    "combat": {
        "title": "Combat",
        "quick_help": "Send a fleet with **Attack**. It fights the ships and defense on the target planet.",
        "summary": "**Combat** starts when a fleet arrives with the mission **Attack**. It meets the ships and the defense on that planet. A fight lasts at most six rounds.",
        "why": "If you win, you bring home resources. If you lose, you lose ships.",
        "how_it_works": (
            "- Spy on the target first with **Phantom Probes**.\n"
            "- Send warships with **Attack**. Take transporters along for the loot.\n"
            "- After a win you take up to half of the stored resources, as much as your ships can carry.\n"
            "- Destroyed units leave a debris field. **Vulture Reclaimers** collect it with **Recycle**. It stays for 7 days.\n"
            "- Both players get a report in **Messages**."
        ),
        "commander_tips": [
            "Research **Weapons Development**, **Armor Technology** and **Shield Technology** before your first attack.",
            "Try out the fight in the **Combat simulator** first.",
            "Without cargo space you win no loot.",
        ],
        "faq": [
            {
                "q": "Who can I attack?",
                "a": "Players with at least a fifth and at most five times your points. Established players who are inactive are an exception.",
            },
            {
                "q": "How often can I attack the same planet?",
                "a": "Up to five times within 24 hours.",
            },
        ],
        "discord_summary": (
            "**Combat**\n"
            "\n"
            "**Combat** starts when a fleet arrives with the mission **Attack**. It meets the ships and the defense on that planet. A fight lasts at most six rounds."
        ),
    },
    "defense": {
        "title": "Defense",
        "quick_help": "Build guns and shields under **Defense**. They protect the selected planet.",
        "summary": "**Defense** means guns and shields that stay on one planet. They fight together with the ships parked there.",
        "why": "It protects your resources, even while your fleet is away.",
        "how_it_works": (
            "- Build the **Defense Factory** on the planet you want to protect.\n"
            "- Open **Defense** and choose what to build.\n"
            "- Stronger units need a higher factory level and research.\n"
            "- Defense stays on its planet. Each planet needs its own."
        ),
        "commander_tips": [
            "Do not leave young colonies unprotected.",
            "**Weapons Development**, **Armor Technology** and **Shield Technology** strengthen your defense too.",
            "Protect the planet that stores the most resources first.",
        ],
        "faq": [
            {
                "q": "How is defense different from ships?",
                "a": "Ships can fly away, defense always stays. Both fight during an attack.",
            },
            {
                "q": "Why can't I build something?",
                "a": "The factory level, the research or the resources on this planet are missing.",
            },
        ],
        "discord_summary": (
            "**Defense**\n"
            "\n"
            "**Defense** means guns and shields that stay on one planet. They fight together with the ships parked there."
        ),
    },
    "command_map": {
        "title": "Command Map",
        "quick_help": "Open the **World map** in the **Galaxy** to see your empire as a map.",
        "summary": "The **Command Map** shows your empire as a map: your homeworld in the middle, your colonies and special places around it.",
        "why": "You see at a glance where you can grow and what there is to explore.",
        "how_it_works": (
            "- Bring your homeworld to development stage 5.\n"
            "- Open **Galaxy** and choose **World map**.\n"
            "- Click a place to see what is there and what you can do.\n"
            "- With higher development stages of the homeworld, more places open up."
        ),
        "commander_tips": [
            "Look at the map before you settle.",
            "New places appear when your homeworld reaches stages 5, 10, 15, 20 and 25.",
            "Lines show the connections between your worlds.",
        ],
        "faq": [
            {
                "q": "Where do I find the map?",
                "a": "Under **Galaxy**, in the **World map** view.",
            },
            {
                "q": "What do I see under Empire?",
                "a": "A table with the production and level of all your planets, not a map.",
            },
            {
                "q": "Do I still need the System view?",
                "a": "Yes, for single planet slots and for expeditions to slot 16.",
            },
        ],
        "discord_summary": (
            "**Command Map**\n"
            "\n"
            "The **Command Map** shows your empire as a map: your homeworld in the middle, your colonies and special places around it."
        ),
    },
    "expeditions": {
        "title": "Expeditions",
        "quick_help": "Send **Odyssey** ships and transporters with **Expedition** to slot 16.",
        "summary": "On **Expeditions** your fleet explores the unknown. It can find resources, containers or ships, but also meet pirates.",
        "why": "You get loot without attacking other players.",
        "how_it_works": (
            "- Build **Odyssey** ships. They and the **Voidrunner** decide how much you find.\n"
            "- Take transporters along so that you can carry more.\n"
            "- Send the fleet with **Expedition** to slot 16 of a system or to a special world on the map.\n"
            "- Choose 1 to 4 hours of stay.\n"
            "- You find the result in **Messages**."
        ),
        "commander_tips": [
            "Warships along for the ride protect against pirates.",
            "The daily count starts again at 00:00 UTC.",
            "Never send your whole fleet, losses can happen.",
        ],
        "faq": [
            {
                "q": "How is this different from colonizing?",
                "a": "Colonizing founds a new planet. An expedition brings loot and comes home.",
            },
            {
                "q": "Where do I send it?",
                "a": "To slot 16 of a system or to an expedition world on the world map.",
            },
            {
                "q": "Why do I find little?",
                "a": "You have too few Odyssey ships, too little cargo space or already many expeditions today. After every 30 expeditions a day the loot drops by 5 percent.",
            },
        ],
        "discord_summary": (
            "**Expeditions**\n"
            "\n"
            "On **Expeditions** your fleet explores the unknown. It can find resources, containers or ships, but also meet pirates."
        ),
    },
    "logistics": {
        "title": "Logistics",
        "quick_help": "Collect or distribute resources between your planets in one step.",
        "summary": "With **Logistics** you move resources between your own planets. You can serve several at once.",
        "why": "You do not have to plan every transport on its own.",
        "how_it_works": (
            "- Open **Logistics** and choose your central planet.\n"
            "- **Collect** brings resources from your other planets to the centre.\n"
            "- **Distribute** sends resources from the centre to your other planets.\n"
            "- Suitable transporters are chosen for you. Check the preview and launch.\n"
            "- Each trip uses one fleet slot."
        ),
        "commander_tips": [
            "To collect, transporters must be on the planets that hold the resources.",
            "To distribute, they must be on the central planet.",
            "Keep fleet slots free if you want to serve many planets.",
        ],
        "faq": [
            {
                "q": "How is this different from Transport?",
                "a": "**Transport** flies to one target. Logistics serves several of your planets together.",
            },
            {
                "q": "Can I supply other players?",
                "a": "No, only your own planets.",
            },
            {
                "q": "Why won't it start?",
                "a": "Transporters, resources, fuel or free fleet slots are missing.",
            },
        ],
        "discord_summary": (
            "**Logistics**\n"
            "\n"
            "With **Logistics** you move resources between your own planets. You can serve several at once."
        ),
    },
    "strategic_worlds": {
        "title": "Strategic Worlds",
        "quick_help": "Special worlds on the map can be settled, explored or salvaged.",
        "summary": "**Strategic Worlds** are special places on the world map. Some you can settle, others you explore or salvage.",
        "why": "Depending on the type you get a colony with its own strengths or loot from an expedition.",
        "how_it_works": (
            "- Open the **World map** and click a world. You see its type, its risk and what it offers.\n"
            "- Mining, industrial, research, fortress and trade worlds can be settled.\n"
            "- Expedition zones, anomaly zones and ruins worlds are explored with **Expedition**.\n"
            "- Wreckage fields are salvaged, also with **Expedition**."
        ),
        "commander_tips": [
            "Look at the type before you send a fleet.",
            "Your colonies count as strategic worlds too once they have a specialization.",
            "Your homeworld always remains your capital.",
        ],
        "faq": [
            {
                "q": "Can I settle every special world?",
                "a": "No. Expedition zones, anomalies, ruins and wreckage fields can only be visited.",
            },
        ],
        "discord_summary": (
            "**Strategic Worlds**\n"
            "\n"
            "**Strategic Worlds** are special places on the world map. Some you can settle, others you explore or salvage."
        ),
    },
    "diplomacy": {
        "title": "Diplomacy",
        "quick_help": "Vote on proposals in **Galactic Politics** and shape your galaxy.",
        "summary": "**Diplomacy** is the big politics of your galaxy. Alliances choose a direction, and everyone with a planet there votes on proposals.",
        "why": "The results give bonuses or drawbacks to everyone in the galaxy.",
        "how_it_works": (
            "- Open **Galactic Politics** and choose a galaxy where you own a planet.\n"
            "- See which direction the alliances have taken: science, military, industry, frontier or neutral.\n"
            "- Vote yes or no on open proposals. A vote usually runs for 72 hours.\n"
            "- Alliance officers can make proposals and set their alliance's direction."
        ),
        "commander_tips": [
            "Check the bonuses of your galaxy before you plan something big.",
            "An alliance can change its direction only every 30 days.",
            "Agree on your votes within the alliance.",
        ],
        "faq": [
            {
                "q": "How is this different from Imperial Directives?",
                "a": "**Imperial Directives** are your personal tasks. Diplomacy concerns the whole galaxy.",
            },
            {
                "q": "Do I need an alliance?",
                "a": "Not to vote. Only alliance officers can make proposals.",
            },
        ],
        "discord_summary": (
            "**Diplomacy**\n"
            "\n"
            "**Diplomacy** is the big politics of your galaxy. Alliances choose a direction, and everyone with a planet there votes on proposals."
        ),
    },
    "imperial_directives": {
        "title": "Imperial Directives",
        "quick_help": "Complete three daily tasks and one weekly task and collect the reward.",
        "summary": "**Imperial Directives** are your personal tasks. You get three every day and one every week.",
        "why": "They reward you for things you do anyway.",
        "how_it_works": (
            "- Open **Imperial Directives** and look at your tasks.\n"
            "- Play as usual. Building, researching and flying count on their own.\n"
            "- When a task is done, collect the reward.\n"
            "- Containers and boosters go to your **Inventory**.\n"
            "- At midnight UTC there are new daily tasks."
        ),
        "commander_tips": [
            "Collect finished tasks before the day ends.",
            "Bigger empires get bigger targets.",
            "Look at your tasks first, then plan your day.",
        ],
        "faq": [
            {
                "q": "How is this different from Galactic Directives?",
                "a": "These tasks are only yours. **Galactic Directives** are votes of a whole galaxy.",
            },
            {
                "q": "Do I have to accept tasks?",
                "a": "No, they are active at once. Unfinished ones are replaced at the next change.",
            },
            {
                "q": "Where are my rewards?",
                "a": "In your **Inventory**, as soon as you have collected them.",
            },
        ],
        "discord_summary": (
            "**Imperial Directives**\n"
            "\n"
            "**Imperial Directives** are your personal tasks. You get three every day and one every week."
        ),
    },
    "world_boss": {
        "title": "World Boss",
        "quick_help": "Attack the boss together with everyone. Your ships are not lost.",
        "summary": "The **World Boss** is a huge enemy that all players fight together. Everyone who does damage gets a reward.",
        "why": "You win containers without losing ships.",
        "how_it_works": (
            "- Open **World Boss** and check whether one is active.\n"
            "- Choose warships from the active planet and attack. They stay at home and are not lost.\n"
            "- After an attack you wait 5 minutes. You have up to 40 attacks per boss.\n"
            "- **Auto-Attack** takes over the repeats.\n"
            "- When the fight is over, collect your reward."
        ),
        "commander_tips": [
            "Start early. A boss normally stays for 48 hours.",
            "More warships do more damage.",
            "Attack together with your alliance, there are extra rewards for it.",
        ],
        "faq": [
            {
                "q": "Do I lose ships?",
                "a": "No.",
            },
            {
                "q": "Where do I find the boss?",
                "a": "Under **World Boss** and in the galaxy.",
            },
            {
                "q": "When do I get my reward?",
                "a": "When the boss is defeated or its time is up, provided you did damage.",
            },
        ],
        "discord_summary": (
            "**World Boss**\n"
            "\n"
            "The **World Boss** is a huge enemy that all players fight together. Everyone who does damage gets a reward."
        ),
    },
    "titans": {
        "title": "Titans",
        "quick_help": "Tame a weakened World Boss and send it on missions.",
        "summary": "**Titans** are World Bosses you have tamed. They live with you and you send them on missions.",
        "why": "Missions bring **Ark Tokens** for the Free Shop.",
        "how_it_works": (
            "- Wait until a World Boss has at most a quarter of its life left.\n"
            "- Try to tame it. One attempt costs 10 hours of **Timekeeper** time and works in 10 percent of cases.\n"
            "- Wait one hour after a failed attempt.\n"
            "- Send your titan on a mission. Longer missions bring more, but fail more often.\n"
            "- In the **Titan hangar** you fly missions yourself and use shards to improve your titan."
        ),
        "commander_tips": [
            "Save enough Timekeeper time before you try.",
            "Keep a place free for a new titan.",
            "Choose short missions if you want to play it safe.",
        ],
        "faq": [
            {
                "q": "Do titans help in fleet battles?",
                "a": "No, they do not make your fleets stronger.",
            },
            {
                "q": "How many titans can I have?",
                "a": "One at first. The Shop has more places, up to four.",
            },
            {
                "q": "What are Ark Tokens for?",
                "a": "You redeem them in the **Shop** under **Free Shop**.",
            },
        ],
        "discord_summary": (
            "**Titans**\n"
            "\n"
            "**Titans** are World Bosses you have tamed. They live with you and you send them on missions."
        ),
    },
    "pirates": {
        "title": "Pirates",
        "quick_help": "Attack pirate bases for loot and protect your planets from raids.",
        "summary": "**Pirates** build bases in the galaxy and attack players. They fly with real fleets that you can see coming.",
        "why": "Pirate bases are targets with loot. Weakly protected planets are in danger.",
        "how_it_works": (
            "- Look for pirate bases in **Galaxy**.\n"
            "- Spy first, then attack with a strong fleet.\n"
            "- When a base is destroyed, everyone who took part gets a share.\n"
            "- Many battles, expeditions and asteroid flights in a galaxy attract more pirates.\n"
            "- Protect your planets with **Defense**."
        ),
        "commander_tips": [
            "Spy before every attack.",
            "Do not leave large stocks lying around unprotected.",
            "Take on a big base together with others.",
        ],
        "faq": [
            {
                "q": "Are pirates real players?",
                "a": "No, they are controlled by the game. Some of their commanders appear in the ranking.",
            },
            {
                "q": "Can my homeworld be destroyed?",
                "a": "No. Colonies, however, can be lost if an enemy wipes out ships and defense and brings a **Planet Breaker**.",
            },
            {
                "q": "Why am I being attacked?",
                "a": "Your galaxy is restless or you have hit the pirates hard.",
            },
        ],
        "discord_summary": (
            "**Pirates**\n"
            "\n"
            "**Pirates** build bases in the galaxy and attack players. They fly with real fleets that you can see coming."
        ),
    },
    "commander_classes": {
        "title": "Commander Classes",
        "quick_help": "Choose a class in the **Skill Tree** and strengthen it with skill points.",
        "summary": "Your **Commander class** sets your focus. It gives bonuses on all your planets that you expand with skill points.",
        "why": "You get stronger at exactly what you enjoy most.",
        "how_it_works": (
            "- Open **Skill Tree** and choose one of five classes.\n"
            "- **Vanguard** is for combat, **Forge Lord** for industry, **Archivist** for research, **Void Admiral** for fleets, **Envoy** for scouting and support.\n"
            "- You get skill points when your score reaches certain marks. Collect them in the Skill Tree.\n"
            "- Unlock skills in order. The big final skills also cost a lot of resources.\n"
            "- Changing class costs **Timekeeper** time: 24 hours the first time, more each time after."
        ),
        "commander_tips": [
            "Choose by what you do most often.",
            "Collect your skill points first, then plan.",
            "Think a class change through, it gets more expensive every time.",
        ],
        "faq": [
            {
                "q": "Does the class replace research?",
                "a": "No, it adds to it.",
            },
            {
                "q": "Can I undo a single skill?",
                "a": "No. Only a class change resets everything, and you get your skill points back.",
            },
            {
                "q": "Does the class apply on all planets?",
                "a": "Yes. Only the resources for final skills come from the selected planet.",
            },
        ],
        "discord_summary": (
            "**Commander Classes**\n"
            "\n"
            "Your **Commander class** sets your focus. It gives bonuses on all your planets that you expand with skill points."
        ),
    },
    "alliance": {
        "title": "Alliance",
        "quick_help": "In an **Alliance** you donate, build projects together and gain bonuses for all members.",
        "summary": "An **Alliance** is a group of players who grow together. You share a treasury, build joint projects and agree on peace or war with other alliances.",
        "why": "Projects give every member bonuses, and allies can protect each other.",
        "how_it_works": (
            "- Open **Alliance** and found your own, join an open one or send an application.\n"
            "- Donate Ferronite, Crytite or Fuel cells. They come from the planet you have selected.\n"
            "- Leaders and officers use the treasury to start projects. Only one runs at a time.\n"
            "- Officers handle applications and, once the **Diplomacy Center** is built, relations with other alliances.\n"
            "- A non-aggression pact blocks attacks between both alliances. Allies can station fleets with you using **Hold**."
        ),
        "commander_tips": [
            "Donate from the planet that has more than it needs.",
            "Officers: fill the treasury before you pick the next project.",
            "Settle a non-aggression pact with your neighbours early.",
        ],
        "faq": [
            {
                "q": "Do alliance points count in the ranking?",
                "a": "No. The alliance has its own experience and level. The alliance ranking adds up the points of its members.",
            },
            {
                "q": "Can the leader leave?",
                "a": "Only after handing leadership to someone else. If the leader is the last member, the alliance is disbanded.",
            },
            {
                "q": "Do the bonuses apply on all my planets?",
                "a": "Yes, on all of them.",
            },
        ],
        "discord_summary": (
            "**Alliance**\n"
            "\n"
            "An **Alliance** is a group of players who grow together. You share a treasury, build joint projects and agree on peace or war with other alliances."
        ),
    },
    "story_ops": {
        "title": "Story Ops",
        "quick_help": "Follow the story, complete tasks and collect **Ark Tokens**.",
        "summary": "**Story Ops** tells the story of Genesis Colonies. You receive messages, make decisions and complete tasks.",
        "why": "You learn more about the world and earn rewards.",
        "how_it_works": (
            "- Open **Story Ops** and read or listen to the message.\n"
            "- Choose an answer when you are asked.\n"
            "- Complete the task by playing on, for example with building, research or flights.\n"
            "- You get the reward automatically. Finished chapters give **Ark Tokens**."
        ),
        "commander_tips": [
            "Your choices change what happens later.",
            "You redeem Ark Tokens in the **Shop** under **Free Shop**.",
            "A sign in the menu shows when a message is waiting.",
        ],
        "faq": [
            {
                "q": "Does the story reset every day?",
                "a": "No, your progress stays.",
            },
            {
                "q": "Do I have to collect rewards?",
                "a": "No, they come by themselves.",
            },
            {
                "q": "Do I need a Commander class?",
                "a": "No, but it can make the story more personal.",
            },
        ],
        "discord_summary": (
            "**Story Ops**\n"
            "\n"
            "**Story Ops** tells the story of Genesis Colonies. You receive messages, make decisions and complete tasks."
        ),
    },
    "liveops_retention": {
        "title": "Season Pass & Login",
        "quick_help": "Collect your daily login gift and level up the **Season Pass**.",
        "summary": "Every day you play there is a login reward. With the **Season Pass** you collect experience and unlock further rewards.",
        "why": "You are rewarded for playing regularly.",
        "how_it_works": (
            "- Open **Login Rewards** once a day and collect the gift. The calendar has 30 days.\n"
            "- If you miss a day, it starts again at day 1.\n"
            "- Open **Season Pass** and complete the daily and weekly tasks.\n"
            "- Collect a reward for every level. There is a free row and a premium row.\n"
            "- When a season ends, a new one starts."
        ),
        "commander_tips": [
            "The day changes at midnight UTC.",
            "If you buy premium later, you still get the levels you already reached.",
            "Do the three daily tasks first, they give the most experience.",
        ],
        "faq": [
            {
                "q": "Do I need premium?",
                "a": "No. The free row has rewards for everyone.",
            },
            {
                "q": "How is this different from Imperial Directives?",
                "a": "They are separate tasks with their own rewards. You can do both.",
            },
            {
                "q": "Where do I get premium?",
                "a": "In the **Shop**. It applies to the current season.",
            },
        ],
        "discord_summary": (
            "**Season Pass & Login**\n"
            "\n"
            "Every day you play there is a login reward. With the **Season Pass** you collect experience and unlock further rewards."
        ),
    },
    "shop_identity": {
        "title": "Shop",
        "quick_help": "Get Timekeeper time, boosters and name styles, with money or with **Ark Tokens**.",
        "summary": "In the **Shop** you find the Season Pass, **Timekeeper** time, boosters, containers and looks for your name.",
        "why": "You save time or make your profile stand out.",
        "how_it_works": (
            "- Open **Shop** and look at the offers.\n"
            "- Under **Premium** you pay with real money.\n"
            "- Under **Free Shop** you pay with **Ark Tokens**, which you earn by playing.\n"
            "- After the purchase the goods are credited to your account."
        ),
        "commander_tips": [
            "Collect your free rewards first.",
            "Ark Tokens and real money are separate, so watch which section you are in.",
            "Other players see your name style in the ranking and in chat, for example.",
        ],
        "faq": [
            {
                "q": "Can I buy resources or ships?",
                "a": "No, neither is for sale.",
            },
            {
                "q": "What does a name style do?",
                "a": "It changes how your name looks to others. It does not make you stronger.",
            },
            {
                "q": "What is the Free Shop?",
                "a": "There you redeem **Ark Tokens** from the story and from titan missions. It costs no real money.",
            },
        ],
        "discord_summary": (
            "**Shop**\n"
            "\n"
            "In the **Shop** you find the Season Pass, **Timekeeper** time, boosters, containers and looks for your name."
        ),
    },
    "inventory": {
        "title": "Inventory",
        "quick_help": "Open containers, use boosters and save **Timekeeper** time here.",
        "summary": "Your **Inventory** holds everything you win: containers, boosters, fragments and other items.",
        "why": "At the right moment they speed up your empire.",
        "how_it_works": (
            "- Open **Inventory** and look at your new items.\n"
            "- Open containers and use boosters.\n"
            "- Turn time items into **Timekeeper** time. It counts for your whole empire.\n"
            "- Use this time on a running building, research or ship job to shorten it.\n"
            "- Trade fragments at the **Collector Market**."
        ),
        "commander_tips": [
            "Save Timekeeper time for very long jobs.",
            "Only start a booster when you can really use it.",
            "Keep fragments, the specialists take them.",
        ],
        "faq": [
            {
                "q": "Why do containers hold no Ferronite?",
                "a": "Containers give items and boosters. You get resources from mines, flights and trade.",
            },
            {
                "q": "Is Timekeeper time used automatically?",
                "a": "No, you decide when and for what.",
            },
            {
                "q": "Where is the Relic Arena?",
                "a": "Here in the **Inventory**, in its own section.",
            },
        ],
        "discord_summary": (
            "**Inventory**\n"
            "\n"
            "Your **Inventory** holds everything you win: containers, boosters, fragments and other items."
        ),
    },
    "collector_exchange": {
        "title": "Collector Market",
        "quick_help": "Trade fragments for boosters and other rewards at the **Collector Market**.",
        "summary": "At the **Collector Market** you trade fragments and collectibles for boosters, tools and other rewards.",
        "why": "Finds you do not need become something useful.",
        "how_it_works": (
            "- Open **Trader Hub** and go to **Collector Market**.\n"
            "- Pick one of four specialists. Each one wants different collectibles.\n"
            "- Choose an offer and check whether you have enough.\n"
            "- Trade. The reward usually goes to your **Inventory**.\n"
            "- Your lifetime collection count stays, even when you trade fragments away."
        ),
        "commander_tips": [
            "Look at all four specialists before you use up your fragments.",
            "The **Energy Engineer** has many boosters for production.",
            "An offer only works if you have the full amount.",
        ],
        "faq": [
            {
                "q": "Do I lose my collection count when I trade?",
                "a": "No. Only your current stock goes down, the lifetime count stays.",
            },
            {
                "q": "Can I trade Ferronite for Crytite here?",
                "a": "No, use the **Resource Exchange** in the **Trader Hub** for that.",
            },
            {
                "q": "Can I get ships here?",
                "a": "Yes, a few offers from the **Scrap Master** give ships.",
            },
        ],
        "discord_summary": (
            "**Collector Market**\n"
            "\n"
            "At the **Collector Market** you trade fragments and collectibles for boosters, tools and other rewards."
        ),
    },
    "asteroids": {
        "title": "Asteroids",
        "quick_help": "Send **Vulture Reclaimers** with **Recycle** to an asteroid and be there first.",
        "summary": "**Asteroids** are short-lived resource fields in the galaxy. Whoever arrives first with **Vulture Reclaimers** takes the resources home.",
        "why": "One good flight can bring more than a long wait for your mines.",
        "how_it_works": (
            "- Look in **Galaxy** for systems with asteroids. Normal fields disappear after about 2 hours.\n"
            "- Send **Vulture Reclaimers** with the mission **Recycle**.\n"
            "- The first fleet to arrive gets the whole field. Whatever does not fit into the cargo hold is lost.\n"
            "- Rare **Mega belts** stay for 6 hours. Each player can take up to 10 percent of one.\n"
            "- A report in **Messages** tells you what you got."
        ),
        "commander_tips": [
            "Compare your flight time with the time left on the field.",
            "Bring enough Reclaimers to carry everything in one go.",
            "Asteroids and debris fields both use **Recycle**. Check your target before you launch.",
        ],
        "faq": [
            {
                "q": "Which ship do I need?",
                "a": "The **Vulture Reclaimer**. Other ships may fly along.",
            },
            {
                "q": "Can the field vanish while I am flying?",
                "a": "Yes. Your fleet then comes home empty and you get a report.",
            },
            {
                "q": "What if someone else was faster?",
                "a": "Then you get nothing from a normal field. On a Mega belt every player has their own share.",
            },
        ],
        "discord_summary": (
            "**Asteroids**\n"
            "\n"
            "**Asteroids** are short-lived resource fields in the galaxy. Whoever arrives first with **Vulture Reclaimers** takes the resources home."
        ),
    },
    "case_battles": {
        "title": "Relic Arena",
        "quick_help": "Stake containers against other players in the **Relic Arena** and win their contents.",
        "summary": "In the **Relic Arena** two to four players each stake the same containers. All are opened at the same time, and the mode decides who gets the contents.",
        "why": "You can win your opponents' finds, but you can also lose your stake.",
        "how_it_works": (
            "- Open **Inventory** and go to **Relic Arena**.\n"
            "- Create a battle or join one. You can stake 1 to 10 containers.\n"
            "- **Standard**: the highest value wins everything. **Crazy**: the lowest value wins everything.\n"
            "- **Terminal**: every round is decided separately. **Share**: the loot is split by value. **Team 2v2**: two against two.\n"
            "- If you cancel a battle before it starts, you get your containers back."
        ),
        "commander_tips": [
            "Only stake containers you can do without.",
            "Read the mode before you join.",
            "Create a private battle if you only want to play with friends.",
        ],
        "faq": [
            {
                "q": "Can I win real money?",
                "a": "No, only items for the game.",
            },
            {
                "q": "Is the draw fair?",
                "a": "Yes. The draw is locked in before the battle and can be checked afterwards.",
            },
            {
                "q": "Can I lose my containers?",
                "a": "Yes. Once the battle starts, your stake is gone.",
            },
        ],
        "discord_summary": (
            "**Relic Arena**\n"
            "\n"
            "In the **Relic Arena** two to four players each stake the same containers. All are opened at the same time, and the mode decides who gets the contents."
        ),
    },
    "galactic_directives": {
        "title": "Galactic Directives",
        "quick_help": "Vote every month for the bonus of your galaxy.",
        "summary": "**Galactic Directives** are monthly votes in each galaxy. The winners give bonuses to all planets there for the next month.",
        "why": "With your vote you help decide what your planets will be better at.",
        "how_it_works": (
            "- Open **Galactic Politics** and choose a galaxy with one of your planets.\n"
            "- Vote for a directive. You have one vote per galaxy and can change it until the vote ends.\n"
            "- At the end of the month the votes are counted.\n"
            "- First place takes full effect the following month, second place at a reduced strength."
        ),
        "commander_tips": [
            "Vote in every galaxy where you own planets.",
            "Read the drawbacks too.",
            "Match your planet policies to the active directive.",
        ],
        "faq": [
            {
                "q": "Does this replace the policies of my planets?",
                "a": "No. You set planet policies yourself for each planet. Both work together.",
            },
            {
                "q": "Does my alliance matter?",
                "a": "No, every player votes for themselves.",
            },
            {
                "q": "Where do I see the exact bonuses?",
                "a": "Under **Galactic Politics**, next to each directive.",
            },
        ],
        "discord_summary": (
            "**Galactic Directives**\n"
            "\n"
            "**Galactic Directives** are monthly votes in each galaxy. The winners give bonuses to all planets there for the next month."
        ),
    },
    "salvage": {
        "title": "Salvage",
        "quick_help": "Send an **Expedition** to a wreckage field on the world map.",
        "summary": "With **Salvage** you fetch loot from wreckage fields on the world map.",
        "why": "You get resources without fighting another player.",
        "how_it_works": (
            "- Open the **World map** and look for a wreckage field.\n"
            "- Click it and check whether you have suitable ships on the selected planet.\n"
            "- Send **Odyssey** ships and transporters with **Expedition**.\n"
            "- The report in **Messages** shows what you salvaged."
        ),
        "commander_tips": [
            "Take enough cargo space.",
            "A debris field after a battle is something else. **Vulture Reclaimers** collect it.",
            "Read the report before you send the next fleet.",
        ],
        "faq": [
            {
                "q": "Do I have to fight?",
                "a": "You do not attack a player here.",
            },
            {
                "q": "How is this different from asteroids?",
                "a": "Asteroids are in star systems, and **Vulture Reclaimers** fetch them with **Recycle**. Wreckage fields are on the world map.",
            },
            {
                "q": "Do I need a special building?",
                "a": "No, only the shipyard for the ships.",
            },
        ],
        "discord_summary": (
            "**Salvage**\n"
            "\n"
            "With **Salvage** you fetch loot from wreckage fields on the world map."
        ),
    },
    "ranking": {
        "title": "Ranking",
        "quick_help": "Points come from everything you have built. Stored resources do not count.",
        "summary": "The **Ranking** compares all players by points. You get points for what you have built.",
        "why": "You see how strong you are and whom you can measure yourself against.",
        "how_it_works": (
            "- Open **Ranking** and look for your place.\n"
            "- Buildings, research, ships, defense and planet development count.\n"
            "- Resources in storage do not count. You only get points when you use them.\n"
            "- Other tables show single areas, for example damage to the **World Boss** or alliances."
        ),
        "commander_tips": [
            "Resources lying around bring you no points.",
            "You can attack players with at least a fifth and at most five times your points.",
            "Anyone absent for 3 days counts as inactive.",
        ],
        "faq": [
            {
                "q": "Do I get points for trading?",
                "a": "No. Only what you build with the resources counts.",
            },
            {
                "q": "Why did I lose points?",
                "a": "You lost ships or defense, or sold ships.",
            },
        ],
        "discord_summary": (
            "**Ranking**\n"
            "\n"
            "The **Ranking** compares all players by points. You get points for what you have built."
        ),
    },
    "auction": {
        "title": "Auction House",
        "quick_help": "Bid resources for containers in the **Auction House**. The highest bid wins.",
        "summary": "In the **Auction House** you bid resources for containers. The highest bid wins when time runs out.",
        "why": "You turn spare resources into boosters and collectibles.",
        "how_it_works": (
            "- Select a planet with plenty of resources. Your bid is paid from there.\n"
            "- Open **Auction House** and pick a container.\n"
            "- Place a bid. Each new bid must be at least 5 percent higher than the last.\n"
            "- If someone outbids you, you get your resources back.\n"
            "- If you win, the container is waiting in your **Inventory**."
        ),
        "commander_tips": [
            "Check the selected planet before you bid.",
            "Auctions run for 6 to 12 hours. Look in again shortly before the end.",
            "Open containers you won in your **Inventory**.",
        ],
        "faq": [
            {
                "q": "Can I win ships?",
                "a": "No, only containers.",
            },
            {
                "q": "Which planet pays?",
                "a": "The one you have selected when you bid.",
            },
        ],
        "discord_summary": (
            "**Auction House**\n"
            "\n"
            "In the **Auction House** you bid resources for containers. The highest bid wins when time runs out."
        ),
    },
    "messages": {
        "title": "Messages",
        "quick_help": "All reports about battles, flights and expeditions land here.",
        "summary": "In **Messages** you find all reports: battles, espionage, expeditions, transports and mail from other players.",
        "why": "You see what happened while you were away.",
        "how_it_works": (
            "- Open **Messages** and choose a category.\n"
            "- Click a message to see the details.\n"
            "- Archive what you no longer need in your inbox.\n"
            "- Reports disappear after 7 days. Mail from players stays."
        ),
        "commander_tips": [
            "Look in here first when you come back.",
            "The number in the menu shows what is unread.",
            "Read important combat reports before they disappear.",
        ],
        "faq": [
            {
                "q": "What is the difference from the chat?",
                "a": "The chat is for live talk. Messages collects reports and mail.",
            },
            {
                "q": "Where do I see how a battle went?",
                "a": "Open the combat report. It shows rounds, losses and loot.",
            },
        ],
        "discord_summary": (
            "**Messages**\n"
            "\n"
            "In **Messages** you find all reports: battles, espionage, expeditions, transports and mail from other players."
        ),
    },
    "referrals": {
        "title": "Referrals",
        "quick_help": "Invite friends with your link and collect containers.",
        "summary": "With **Referrals** you invite friends. If they really play, you both get rewards.",
        "why": "You get containers, and your friends start with a gift.",
        "how_it_works": (
            "- Open **Referrals** and copy your link or code.\n"
            "- Send it to friends.\n"
            "- An invitation counts when the account is at least 24 hours old and has a planet at development stage 3.\n"
            "- Collect your rewards at 1, 3, 5, 10, 25 and 50 friends."
        ),
        "commander_tips": [
            "Share your link right when friends sign up.",
            "Help your friends to development stage 3.",
            "Second accounts on the same connection do not count.",
        ],
        "faq": [
            {
                "q": "Can I change who invited me?",
                "a": "No, a code can be used only once per account.",
            },
            {
                "q": "What do I get?",
                "a": "Containers for your **Inventory**. The more friends, the better the container.",
            },
        ],
        "discord_summary": (
            "**Referrals**\n"
            "\n"
            "With **Referrals** you invite friends. If they really play, you both get rewards."
        ),
    },
    "influence": {
        "title": "Influence",
        "quick_help": "The coloured areas on the world map show who is settled where.",
        "summary": "**Influence** is the coloured area around your planets on the world map. It shows where your empire is. Other empires have their own colours.",
        "why": "You see at a glance what belongs to you and who your neighbours are.",
        "how_it_works": (
            "- Open **Galaxy** and choose **World map**.\n"
            "- Look at the coloured areas around the planets.\n"
            "- Settle new worlds and your area grows."
        ),
        "commander_tips": [
            "Check who is nearby before you settle.",
            "Gaps between your planets are normal.",
            "The colours give neither protection nor strength.",
        ],
        "faq": [
            {
                "q": "Does influence give bonuses?",
                "a": "No, it is only for orientation.",
            },
            {
                "q": "Do I see other players?",
                "a": "Yes, other empires appear in their own colours.",
            },
        ],
        "discord_summary": (
            "**Influence**\n"
            "\n"
            "**Influence** is the coloured area around your planets on the world map. It shows where your empire is. Other empires have their own colours."
        ),
    },
    "faq_general": {
        "title": "First Steps",
        "quick_help": "Start with mines and energy, then research, then ships.",
        "summary": "Short answers for your first hours: where to start and where to find help.",
        "why": "You lose no time and avoid the usual beginner mistakes.",
        "how_it_works": (
            "- Build the **Ferronite Mine**, the **Crytite Extractor** and the **Solar Collector Field**.\n"
            "- Build the **Research Lab** and start your first research.\n"
            "- Build the **Command Center** and the **Orbital Shipyard**, then your first ships.\n"
            "- Look at **Imperial Directives** every day and collect your rewards."
        ),
        "commander_tips": [
            "Do not let your building queue run dry.",
            "Check which planet is selected before you spend resources.",
            "Join an alliance early.",
        ],
        "faq": [
            {
                "q": "What should I do first?",
                "a": "Build mines and energy, and always keep one building job and one research running.",
            },
            {
                "q": "Why is a topic locked?",
                "a": "It opens when you reach a certain stage, own a building or visit the matching page.",
            },
            {
                "q": "Where do I find help?",
                "a": "Here in the Codex. What happened to your fleets is in **Messages**.",
            },
        ],
        "discord_summary": (
            "**First Steps**\n"
            "\n"
            "Short answers for your first hours: where to start and where to find help."
        ),
    },
    "threat_net": {
        "title": "Radar",
        "quick_help": "The **Deep-Space Radar Array** shows foreign fleets near you.",
        "summary": "The **Radar** shows foreign fleets near your planets. The higher it is, the further you see.",
        "why": "You see danger early and can bring your fleet to safety.",
        "how_it_works": (
            "- Build the **Deep-Space Radar Array**.\n"
            "- Every level adds 2 star systems of range.\n"
            "- You see attacks, espionage and stationing in range, with target and arrival time.\n"
            "- The closer the fleet is and the higher your radar, the more you learn: first the owner, later the ships.\n"
            "- From level 5 you also see into the neighbouring galaxies."
        ),
        "commander_tips": [
            "Build radar first where you have many neighbours.",
            "When an attack is coming, send ships and resources away or strengthen your defense.",
        ],
        "faq": [
            {
                "q": "Am I warned without radar?",
                "a": "Yes. You always see fleets flying directly to your planets.",
            },
            {
                "q": "What does a higher radar bring?",
                "a": "You see further and learn more about the fleets.",
            },
        ],
    },
    "vault_raid": {
        "title": "Vault Raid",
        "quick_help": "Take ground troops along on an **Attack** to raid the enemy vault.",
        "summary": "A **vault raid** is an attack on another player's **Secret Vault**. After you win the battle in orbit, your ground troops land.",
        "why": "You can steal **Timekeeper** time and containers. In return you must protect your own vault.",
        "how_it_works": (
            "- Build the **Orbital Barracks**.\n"
            "- Train troops under **Defense** in the **Ground Troops** section.\n"
            "- Load troops when you launch an **Attack**. Larger ships have more room for them.\n"
            "- If you win in orbit, the troops fight on the ground on their own.\n"
            "- If they win, you get up to 6 hours of Timekeeper time and up to 5 containers."
        ),
        "commander_tips": [
            "**Breach Teams** are good for attacking, **Vault Guards** for defending.",
            "If the raid fails, you lose nearly all the troops you sent.",
        ],
        "faq": [
            {
                "q": "When does the raid start?",
                "a": "Right after you win in orbit, if you have troops on board.",
            },
            {
                "q": "What can be stolen?",
                "a": "At most 6 hours of Timekeeper time and 5 containers. Resources are part of the normal loot.",
            },
        ],
    },
}


def en_locale_keys() -> dict[str, str]:
    """Flatten CODEX_EN_SECTIONS to i18n keys matching DE generator output."""
    from game.knowledge_parser import locale_keys_for_article

    keys: dict[str, str] = {}
    for codex_id, sections in CODEX_EN_SECTIONS.items():
        normalized: dict[str, object] = {}
        for k, v in sections.items():
            if k == "faq" and isinstance(v, list):
                normalized["faq"] = v
            elif k == "commander_tips" and isinstance(v, list):
                normalized["commander_tips"] = v
            else:
                normalized[k] = v
        meta = {"title": normalized.pop("title", "")}
        keys.update(locale_keys_for_article(codex_id, normalized, meta))
    return keys

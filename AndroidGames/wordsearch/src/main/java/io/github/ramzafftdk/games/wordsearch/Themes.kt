package io.github.ramzafftdk.games.wordsearch

/** A topic and the words that can be hidden for it. */
class Theme(val name: String, val words: List<String>)

object Themes {
    val all = listOf(
        Theme("Animals", listOf("CAT", "DOG", "HORSE", "RABBIT", "TURTLE", "ZEBRA", "TIGER", "MONKEY", "EAGLE", "OTTER", "BEAVER", "GOAT", "SHEEP", "PARROT", "WHALE", "DOLPHIN", "LIZARD", "FOX", "BADGER", "MOOSE")),
        Theme("Fruit", listOf("APPLE", "BANANA", "CHERRY", "GRAPE", "LEMON", "MANGO", "PEACH", "PEAR", "PLUM", "ORANGE", "KIWI", "MELON", "LIME", "APRICOT", "PAPAYA", "FIG", "GUAVA", "COCONUT")),
        Theme("Weather", listOf("RAIN", "SNOW", "CLOUD", "STORM", "WIND", "SUNNY", "FOG", "HAIL", "FROST", "THUNDER", "BREEZE", "MIST", "SLEET", "RAINBOW", "DRIZZLE", "HUMID", "ICE", "GALE")),
        Theme("Kitchen", listOf("SPOON", "FORK", "KNIFE", "PLATE", "BOWL", "CUP", "KETTLE", "OVEN", "TOASTER", "PAN", "LADLE", "WHISK", "GRATER", "SINK", "APRON", "TEAPOT", "MUG", "JUG")),
        Theme("Garden", listOf("ROSE", "TULIP", "DAISY", "SEED", "SOIL", "SPADE", "RAKE", "HOSE", "SHED", "FENCE", "LAWN", "HEDGE", "IVY", "MOSS", "POND", "BENCH", "TROWEL", "BLOOM")),
        Theme("Ocean", listOf("WAVE", "SHELL", "CRAB", "CORAL", "SAND", "TIDE", "SQUID", "OYSTER", "ANCHOR", "BOAT", "REEF", "SEAL", "SHARK", "KELP", "BEACH", "LOBSTER", "STARFISH", "ISLAND")),
        Theme("Music", listOf("PIANO", "DRUM", "FLUTE", "GUITAR", "VIOLIN", "HARP", "TRUMPET", "BANJO", "CELLO", "TUBA", "SONG", "CHOIR", "RHYTHM", "MELODY", "TEMPO", "NOTE", "BAND", "OBOE")),
        Theme("Sports", listOf("TENNIS", "GOLF", "SOCCER", "HOCKEY", "RUGBY", "BOXING", "ROWING", "SKIING", "CRICKET", "ARCHERY", "JUDO", "KARATE", "BOWLING", "CYCLING", "SURFING", "DIVING", "POLO", "SAILING")),
        Theme("Space", listOf("PLANET", "COMET", "MOON", "STAR", "ORBIT", "ROCKET", "GALAXY", "NEBULA", "METEOR", "SATURN", "MARS", "VENUS", "EARTH", "JUPITER", "ASTEROID", "ECLIPSE", "COSMOS", "PLUTO")),
        Theme("Vegetables", listOf("CARROT", "POTATO", "ONION", "PEPPER", "CELERY", "SPINACH", "LETTUCE", "CABBAGE", "PEA", "BEAN", "LEEK", "RADISH", "TURNIP", "GARLIC", "PUMPKIN", "SQUASH", "KALE", "BEET")),
    )
}
